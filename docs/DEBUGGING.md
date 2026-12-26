# Watch the code run, line by line

For VS Code on Windows. The debugger stops the program at a line you choose, and you look at every value before it goes on.

## Once

1. Open the folder `C:\Projects\l2c-agent` in VS Code (**File > Open Folder**).
2. Press `Ctrl+Shift+X`, search **Python** (by Microsoft) and install it. The debugger comes with it.
3. Press `Ctrl+Shift+P`, type `Python: Select Interpreter`, press Enter, and choose the one with `.venv` in it.

## Set the seven stops

For each row: press `Ctrl+P`, paste the text of the column "Where", press Enter, then press `F9`. A red dot appears left of the line number. VS Code remembers the dots.

| Stop | Where | The line begins with | Kind | Look at |
|---|---|---|---|---|
| 1 | `apps/read_message.py:37` | `free = PlainCodeExtractor()` | Plain code | `message`: the buyer's text. The free reader is next |
| 2 | `apps/read_message.py:47` | `got = chosen_reader(` | Plain code | `free`: what the free reader understood. `unsure`: why it is not enough |
| 3 | `agents/requirement_extractor.py:136` | `reply = self.client.complete(` | **LLM agent** | `user`: exactly what will be sent, with phone numbers hidden. `worst`: the most this call can cost |
| 4 | `agents/requirement_extractor.py:90` | `data = json.loads(` | Plain code | `text`: the raw answer of the LLM. It is only text until the next lines have checked it |
| 5 | `core/leads/catalogue_check.py:31` | `named = sold_names(message)` | Plain code | `read`: does an item say `OTHER`? Then the check has work to do |
| 6 | `core/leads/clarify.py:101` | `if why := _for_a_person(read):` | Plain code | `read` is all this part gets. The buyer's text is not here |
| 7 | `apps/read_message.py:62` | `if step.draft:` | Plain code | `step`: `action`, `why` and the `draft` question |

## Run it

Press `Ctrl+Shift+D`, choose a line in the list at the top, and press `F5`.

| Choice | What it runs | Cost |
|---|---|---|
| 1. One message, all the way | All seven stops, if `LLM_LIVE=1` in `.env` | About 0.0005 US dollars |
| 2. One message, LLM off | Stop 1, then it ends with "a person reads this message" | Free |
| 3. Draft questions for the practice messages | The practice messages, then 5,083 synthetic leads. It stops at stop 6 for every one of them, so press `Shift+F5` when you have seen enough | Free |
| 4. The test file that is open | One test file, for example `tests/test_clarify.py`. It also stops at stop 6 many times | Free |

A box asks for the message. Press Enter to take the example, or type your own. Make messages up; never paste a real buyer's.

| Key | What it does |
|---|---|
| `F5` | Go on to the next stop |
| `F10` | Run this line and stop at the next one |
| `F11` | Go inside the function on this line |
| `Shift+F11` | Finish this function and go back |
| `Shift+F5` | Stop everything |

## Three things to know

- **Your API key is in memory while the program runs.** Don't open `client` or `self` in the Variables panel while you share your screen or take a screenshot.
- The clock keeps running while you look. After stop 3 the "seconds" of that call are too long. The cost is right.
- `F10` on stop 3 is the moment the message leaves your laptop. `Shift+F5` before it means nothing is sent.

The line numbers are checked by `tests/test_debugging_guide.py`, so this page cannot go out of date without a red test.
