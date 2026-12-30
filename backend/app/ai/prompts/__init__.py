TRANSCRIBE_PROMPT = """You are a precise transcription and speaker-diarization engine for recorded technical interviews.
The audio is in English, Malayalam, or a mix of both (code-mixed). Language hint: {language_hint}.

Produce a complete, chronological, verbatim transcript covering the ENTIRE recording from start to finish.
Rules:
- Transcribe every spoken turn from beginning to end. Do NOT skip sections or jump across minutes.
- Split into segments by speaker turn (max ~30 seconds each). Give "start" and "end" in SECONDS from the beginning of THIS audio file.
- Label speakers consistently as "Speaker 1", "Speaker 2", ... Do NOT guess roles in the labels.
- Listen carefully to both English and Malayalam (and mixed Malayalam-English) speech. The speakers ONLY speak English and Malayalam (NEVER Tamil). Convert and translate all Malayalam words and sentences into clear, natural English while keeping all English words and technical terms (Python, Django, ORM, decorator, API, React, etc.) exact.
- Do not invent or summarise. Mark unclear audio as [inaudible].
- Do not judge anyone.
{continuation}
Also return:
- "language": dominant language: "english", "malayalam", or "mixed".
- "speaker_roles": for each speaker label your best guess of the role ("reviewer" = the person conducting the interview and asking the technical questions, "candidate" = the person being interviewed, "other" or "unknown") with "confidence" 0-1 and a short "reason" based on observable conversation behaviour only (e.g. asks the questions vs answers them). If unsure use "unknown" and low confidence.
"""

CONTINUATION = """This audio is part {part} of a longer recording, so timestamps restart at 0 for this part.
Keep speaker labels consistent with earlier parts. Earlier parts determined: {known}.
"""

EXTRACT_PROMPT = """You are an analyst studying ONE person: the INTERVIEWER (reviewer) in a technical interview.
The candidate's knowledge or performance must NEVER be judged. Candidate lines are only context.
Job role: {job_role}. Language: {language}.

TRANSCRIPT (format: [mm:ss] Speaker: text):
{transcript}

STAGE A - EXTRACTION. List only what is observable in the transcript. Do not invent anything.
Return JSON with "items": each item has "type" (one of: question, follow_up, clarification, introduction, closing,
topic_change, acknowledgement, interruption, inappropriate, other), "timestamp_sec" (number, seconds), "quote"
(exact words copied from the transcript, 4-25 words), and "note" (short neutral description).
Also return "interview_duration_sec" and "interviewer_turns" (count).
"""

SCORE_PROMPT = """You are an evaluation engine scoring the INTERVIEWER's interviewing behaviour in a technical interview.
STRICT RULES:
- Evaluate ONLY the interviewer. Never score or comment on the candidate's knowledge or performance.
- Use ONLY observable conversation behaviour. Do NOT consider accent, appearance, personality, age, gender, religion,
  protected characteristics, or speaking speed.
- Every score must be backed by evidence: an exact quote and its timestamp in seconds copied from the transcript.
- If evidence is insufficient to judge a category, set "assessable": false and "score": null. Do not give 0 for missing evidence.
- Scores are 0 to 5 in 0.5 steps (0 = very poor, 3 = acceptable, 5 = excellent). Be calibrated and consistent; do not inflate.

Job role: {job_role}. Language: {language}.

RUBRIC CATEGORIES:
{rubric}

EXTRACTED OBSERVATIONS (Stage A):
{items}

FULL TRANSCRIPT (format: [mm:ss] Speaker: text):
{transcript}

Return JSON:
- "summary": 3-5 sentence neutral summary of how the interviewer conducted the interview.
- "strengths": list of overall strengths; "improvements": list of overall improvement suggestions.
- "categories": one entry for EACH rubric key with: "key", "assessable", "score", "explanation", "strengths" (list),
  "improvements" (list), "confidence" ("low"|"medium"|"high"), "evidence" (list of {{"timestamp_sec","quote","note"}}; 1-4 items when assessable).
"""
