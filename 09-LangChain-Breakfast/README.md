# Ask LangChain for Five Breakfast Ideas

From this folder in PowerShell, create a virtual environment, install the dependency, and set your OpenAI API key for this session.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:OPENAI_API_KEY = '<your OpenAI API key>'
.\.venv\Scripts\python.exe breakfast.py
.\.venv\Scripts\python.exe breakfast.py
```

`invoke()` returns an `AIMessage`. The script prints its `content` so the terminal shows the five ideas without message metadata. The prompt defines healthy breakfasts as having protein, fiber, and little or no added sugar.

Compare the two lists. A temperature of zero reduces variation, while a fixed list would guarantee the same ideas each time.

You can also set `OPENAI_API_KEY` in a local `.env` file next to `breakfast.py`. An existing shell variable takes precedence.
