"""The exact 100-point rubric. Do not change weights without management sign-off."""

RUBRIC = [
    {"key": "question_quality", "name": "Technical Question Quality", "weight": 20,
     "guide": "Are the technical questions relevant to the job role, clear, well-formed, at an appropriate "
              "difficulty, and varied in topic?"},
    {"key": "depth_probing", "name": "Technical Depth and Probing", "weight": 20,
     "guide": "Does the interviewer follow up on answers, ask 'why/how', increase depth, and test beyond "
              "surface-level definitions?"},
    {"key": "understanding_responses", "name": "Understanding Candidate Responses", "weight": 15,
     "guide": "Does the interviewer correctly understand answers, ask relevant clarifying questions, "
              "and react accurately (not misjudging correct/incorrect answers)?"},
    {"key": "structure", "name": "Interview Structure", "weight": 15,
     "guide": "Introduction, logical flow between topics, coverage of the role, and a proper closing "
              "(candidate questions, next steps)."},
    {"key": "communication", "name": "Communication and Clarity", "weight": 10,
     "guide": "Clear, unambiguous questions and instructions; allows the candidate to finish; rephrases "
              "when needed. Do NOT judge accent or speaking speed."},
    {"key": "time_management", "name": "Time Management", "weight": 10,
     "guide": "Balanced time across topics, no excessive time on a single topic, appropriate pacing, "
              "adequate time for candidate's answers, and finishing in a sensible time."},
    {"key": "professionalism", "name": "Professionalism and Fairness", "weight": 10,
     "guide": "Respectful, neutral and consistent treatment, no bias, no interrupting rudely, "
              "constructive tone, no inappropriate remarks."},
]

RUBRIC_BY_KEY = {c["key"]: c for c in RUBRIC}
assert sum(c["weight"] for c in RUBRIC) == 100
PROMPT_VERSION = "v1"
