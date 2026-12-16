#!/bin/zsh
cd "${0:A:h}"
unset GEMINI_API_KEY GOOGLE_API_KEY
python3 run.py "$@"
