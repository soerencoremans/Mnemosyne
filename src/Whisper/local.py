import whisper


def transcribe_audio(audio_file_path: str) -> str:
    """
    Transcribes the given audio file using OpenAI's Whisper model.

    Parameters:
    -----------
    audio_file_path : str
        The path to the audio file to transcribe.

    Returns:
    --------
    str
        The transcribed text.
    """
    # Load the Whisper model (choose a model size: "tiny", "base", "small", "medium", "large")
    model = whisper.load_model("base")
    result = model.transcribe(audio_file_path)

    return result["text"]


if __name__ == "__main__":
    # Example usage
    audio_path = "/home/soeren/Downloads/TUM_Institute_for_Advanced_Study_2.m4a"  # Replace with your audio file path

    transcribed_text = transcribe_audio(audio_path)
    print("Transcribed Text:\n", transcribed_text)
