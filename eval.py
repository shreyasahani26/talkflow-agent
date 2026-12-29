"""Measure intent accuracy on phrases the model was not trained on:  python eval.py"""
import json
from pathlib import Path

from app.nlu import model

cases = json.loads((Path(__file__).parent / "data" / "eval.json").read_text(encoding="utf-8"))
wrong = [(text, want, model.predict(text)[0]) for text, want in cases if model.predict(text)[0] != want]
print(f"Intent accuracy: {len(cases) - len(wrong)}/{len(cases)} = {100 * (1 - len(wrong) / len(cases)):.1f}%")
for text, want, got in wrong:
    print(f"  missed: {text!r}  expected {want}, got {got}")
