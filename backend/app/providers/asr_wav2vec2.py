from __future__ import annotations

from pathlib import Path

from backend.app.core.errors import ProviderUnavailable
from backend.app.providers.base import Transcript
from backend.app.providers.ctc_words import mean_word_conf, words_from_ctc_logits
from backend.app.providers.models_config import load_models_roles
from backend.app.providers.paths import wav2vec_asr_dir
from backend.app.providers.util import (
    pcm16_to_float32,
    resolve_models_root,
    thread_with_timeout,
)


class Wav2Vec2AsrProvider:
    name = "wav2vec2-base-960h-ctc"

    def __init__(
        self,
        *,
        models_root: Path | None = None,
        timeout_s: float = 120.0,
        model_dir: Path | None = None,
    ) -> None:
        self._models_root = models_root or resolve_models_root()
        self._model_dir = model_dir
        self._timeout_s = timeout_s
        self._model: object | None = None
        self._processor: object | None = None
        roles = load_models_roles()
        self.name = roles.asr_b_id

    def load(self) -> None:
        self._ensure_loaded()

    def unload(self) -> None:
        self._model = None
        self._processor = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        model_dir = self._model_dir or wav2vec_asr_dir(self._models_root)
        if not model_dir.is_dir() or not any(model_dir.iterdir()):
            raise ProviderUnavailable(f"wav2vec2 ASR-B model missing: {model_dir}")
        try:
            from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        except ImportError as exc:
            raise ProviderUnavailable(
                "transformers/torch not installed (install uv group pron)"
            ) from exc

        try:
            self._processor = Wav2Vec2Processor.from_pretrained(model_dir)
            self._model = Wav2Vec2ForCTC.from_pretrained(model_dir)
            self._model.eval()  # type: ignore[union-attr]
        except (OSError, RuntimeError, ValueError) as exc:
            raise ProviderUnavailable(f"failed to load wav2vec2 from {model_dir}: {exc}") from exc

    def _transcribe_sync(self, pcm16: bytes, sr: int) -> Transcript:
        self._ensure_loaded()
        import torch

        audio, n_samples = pcm16_to_float32(pcm16)
        inputs = self._processor(audio, sampling_rate=sr, return_tensors="pt", padding=True)  # type: ignore[union-attr]
        with torch.no_grad():
            logits = self._model(inputs.input_values).logits  # type: ignore[union-attr]

        tokenizer = self._processor.tokenizer  # type: ignore[union-attr]
        blank_id = int(tokenizer.pad_token_id or 0)

        def decode_id(tid: int) -> str:
            piece = tokenizer.convert_ids_to_tokens(tid)
            return "" if piece is None else str(piece)

        text, words = words_from_ctc_logits(
            logits[0].cpu().numpy(),
            blank_id=blank_id,
            num_audio_samples=n_samples,
            sample_rate=sr,
            decode_id=decode_id,
        )
        if not text:
            text = self._processor.batch_decode(torch.argmax(logits, dim=-1))[0].strip()  # type: ignore[union-attr]
        return Transcript(
            text=text,
            words=words,
            avg_conf=mean_word_conf(words),
            model=self.name,
            verbatim=True,
        )

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        _ = hints
        return await thread_with_timeout(
            lambda: self._transcribe_sync(pcm16, sr),
            self._timeout_s,
            label="wav2vec2 ASR-B",
        )
