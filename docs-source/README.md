# Sources des documents et vidéos DocSoins

Tout se lance depuis ce dossier, dans l'aperçu uniquement (données fictives).

1. `python seed.py` : crée les patients et rendez-vous fictifs (seed_state.json).
2. `python capture.py doctor secretary mobile report video` puis `python capture_cancel.py` : captures dans shots/.
3. `python build.py` : 4 documents Word/PowerPoint + PDF dans out/docs/ (polices dans fonts/, à installer pour les PDF).
4. `python video1.py` : vidéo 1 (9:16, avec et sans voix) dans video/v1/. Voix OpenAI tts-1-hd « onyx ».
5. `python seed.py clean` : supprime toutes les données fictives.
