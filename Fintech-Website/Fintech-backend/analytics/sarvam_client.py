from .ai_gateway import synthesize, transcribe, translate


class SarvamClient:
    def translate(self, text, source_lang, target_lang):
        return translate(text, source_lang, target_lang)

    def synthesize(self, text, language_code):
        return synthesize(text, language_code)

    def transcribe(self, audio_bytes, filename='application.wav', content_type='audio/wav'):
        return transcribe(audio_bytes)
