"""Optional background 'Hey Jarvis' wake-word listener using openWakeWord.

Install optional audio deps to enable hardware mic wake-word detection:
  pip install openwakeword sounddevice numpy httpx
Otherwise use the built-in browser Web Speech 'Hey Jarvis' mode in JARVIS Mode UI.
"""
import os
import sys
import time


def run_wake_word_loop(backend_url: str = "http://127.0.0.1:8000", threshold: float = 0.55) -> None:
    try:
        import numpy as np  # type: ignore
        import sounddevice as sd  # type: ignore
        from openwakeword.model import Model  # type: ignore
    except ImportError:
        print(
            "openWakeWord / sounddevice / numpy are not installed.\n"
            "Install them with: pip install openwakeword sounddevice numpy\n"
            "Tip: The web dashboard already includes a zero-install Web Speech 'Hey Jarvis' wake-word mode."
        )
        sys.exit(0)

    print("Loading openWakeWord ('hey_jarvis')...")
    model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    sample_rate = 16000
    chunk = 1280

    print(f"Listening for 'Hey Jarvis' (threshold={threshold}). Press Ctrl+C to stop.")
    with sd.InputStream(samplerate=sample_rate, channels=1, dtype="int16", blocksize=chunk) as stream:
        while True:
            audio, _ = stream.read(chunk)
            samples = np.frombuffer(audio, dtype=np.int16)
            scores = model.predict(samples)
            score = scores.get("hey_jarvis", 0.0)
            if score >= threshold:
                print(f"[{time.strftime('%H:%M:%S')}] Wake word detected! score={score:.2f} -> Ready for command via {backend_url}")
                time.sleep(1.5)


if __name__ == "__main__":
    url = os.environ.get("JARVIS_BACKEND_URL", "http://127.0.0.1:8000")
    run_wake_word_loop(backend_url=url)
