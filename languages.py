"""
Spoken languages
================
Which speech engine and settings to use for each language.

* Whisper (built in) knows English, Hausa, Yoruba, Swahili, French and ~90
  others, but NOT Twi, Ga, Ewe, Fante, Dangme or Nzema.
* Twi / Akan uses the Ghana NLP community's Whisper model fine-tuned on Akan
  (ghananlpcommunity/whisper-large-v3-turbo-akan-ct2, CC BY-SA 4.0).
* Ga, Ewe, Fante, Dangme and Nzema use Khaya AI's DONDO Southern Ghana model
  (KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en, Apache-2.0), run through
  ONNX so no PyTorch is needed. See ghana_asr.py.

Models download the first time a language is used and are kept afterwards.

"Ghanaian English" and "Nigerian English / Pidgin" stay on Whisper English but
give it a vocabulary hint (names, church words, local expressions), which
helps it spell what African English speakers actually say.
"""

GH_HINT = ("Praise the Lord! Hallelujah. Amen. Jesus Christ, Holy Spirit, God Almighty. "
           "Awurade, Onyame, Nyame, Yesu Kristo, Ataa Naa Nyonmo, Mawu. "
           "Pastor, Apostle, Prophet, Bishop, Reverend, Elder, Deaconess, Papa, Mama. "
           "Offering, tithe, testimony, anointing, deliverance, crusade, all-night. "
           "Accra, Kumasi, Tema, Kasoa, Takoradi, Ghana. Chale, ei, herh, ahh, eii, ayekoo, akwaaba.")
NG_HINT = ("Praise the Lord! Hallelujah. Amen. Jesus Christ, Holy Ghost, Chineke, Olorun, Oluwa. "
           "Pastor, Daddy G.O., Mummy, Brethren. Abeg, wahala, oya, na wa, how far, "
           "no wahala, wetin, dey, sabi, omo, chai, haba. Lagos, Abuja, Port Harcourt, Naija.")

LANGS = {
    # code: (label, engine, whisper_language or khaya_language, initial_prompt)
    "auto":  ("Detect automatically", "whisper", None, None),
    "en":    ("English", "whisper", "en", None),
    "en-gh": ("Ghanaian English (church words, names)", "whisper", "en", GH_HINT),
    "en-ng": ("Nigerian English / Pidgin", "whisper", "en", NG_HINT),
    "tw":    ("Twi / Akan (Asante, Akuapem)", "akan", None, None),
    "fat":   ("Fante", "khaya", "Fante", None),
    "gaa":   ("Ga", "khaya", "Ga", None),
    "ee":    ("Ewe", "khaya", "Ewe", None),
    "ada":   ("Dangme (Adangme)", "khaya", "Adangme", None),
    "nzi":   ("Nzema", "khaya", "Nzema", None),
    "ha":    ("Hausa", "whisper", "ha", None),
    "yo":    ("Yoruba", "whisper", "yo", None),
    "sw":    ("Swahili", "whisper", "sw", None),
    "fr":    ("French", "whisper", "fr", None),
}

AKAN_MODEL = "ghananlpcommunity/whisper-large-v3-turbo-akan-ct2"


def resolve(code):
    """Language code (or any plain Whisper code such as 'de') -> settings dict."""
    code = (code or "auto").strip()
    if code in LANGS:
        label, engine, lang, prompt = LANGS[code]
    else:                                   # any other Whisper language code
        label, engine, lang, prompt = code, "whisper", code, None
    return {"code": code, "label": label, "engine": engine, "lang": lang, "prompt": prompt}


def choices():
    return {k: v[0] for k, v in LANGS.items()}
