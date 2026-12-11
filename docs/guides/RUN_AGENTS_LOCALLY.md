# Guide: running the AI agents and bots on your laptop

**Who this is for:** any teammate. You don't need to know how to code.
**Time:** about 1 hour of setup, mostly waiting for downloads. After that the laptop does the work, and you can leave it running overnight.
**Cost:** free. No accounts to pay for and no API keys.
**Have an AI coding agent?** It can do all of this for you: follow Part A of [SETUP_WITH_AN_AI_AGENT.md](SETUP_WITH_AN_AI_AGENT.md).

---

## What you're doing, in plain words

- We built a **fake bank** for testing. Every customer, name, account and rupee in it is made up.
- AI agents and simple bots use the bank as if they were customers. Each visit becomes one **session**: a record of every click, page and payment. Our scoring system learns from these sessions.
- We need a lot of them: about **700 AI-agent sessions** and **400 bot sessions**. Your laptop makes them while you sleep.
- The AI models run **on your own laptop**, so nothing is sent to the internet.
- Your job: install the tools once, start a batch, keep the laptop plugged in, and upload the results folder when it's done.

---

## Step 1: Check your laptop and find your role (5 minutes)

**Windows:** press `Ctrl + Shift + Esc` to open Task Manager, then open the **Performance** tab.
- Click **Memory** and note the total (for example, 16 GB).
- Click each **GPU** entry and look for **NVIDIA** and **Dedicated GPU memory** (for example, 8.0 GB).

**Mac:** Apple menu → **About This Mac**. Note the **Chip** (M1, M2, M3, M4 or Intel) and the **Memory**.

| What you have | Your role |
|---|---|
| NVIDIA graphics card with **8 GB or more** dedicated memory | **Agent runner**: all three AI agents, bigger models |
| Mac with an **M1/M2/M3/M4** chip and **16 GB or more** memory | **Agent runner** (a bit slower than NVIDIA) |
| NVIDIA card with 4–6 GB, **or** 16 GB memory and no NVIDIA card, **or** a Mac with 8 GB | **Light agent runner**: smaller models. The smoke test in Step 5 confirms whether this works |
| Anything else | **Bot runner**: bots need no AI and run on any laptop |

Post your role, memory and graphics card in the team chat.
*(An AMD Radeon card sometimes works. Do the light-agent setup and let the smoke test decide.)*

---

## Step 2: Install the tools (one time)

Install these in order. **Restart the laptop when you've finished.**

| # | Install | Who | How |
|---|---|---|---|
| 1 | **GitHub Desktop** | everyone | [desktop.github.com](https://desktop.github.com) → install → sign in. The lead will share the KYA repository with you. Then **File → Clone repository**, pick KYA and click Clone. Note the folder it uses, usually `Documents\GitHub\KYA`. |
| 2 | **Python 3.13** (exactly 3.13, so everyone's results match) | everyone | [python.org/downloads](https://www.python.org/downloads/) → find **Python 3.13** in the list → download the installer. On Windows, **tick "Add python.exe to PATH"** at the bottom of the first screen, then click Install Now. |
| 3 | **Node.js (LTS)** | agent runners | [nodejs.org](https://nodejs.org) → the **LTS** button → install with the default options. |
| 4 | **Ollama** | agent runners | [ollama.com/download](https://ollama.com/download) → install. It runs quietly in the background, and a llama icon appears near the clock. |

---

## Step 3: Set up Ollama, the program that runs the AI models (agent runners only)

1. **Set the context length** (how much of a web page the AI can read at once):
   - Open the Ollama app → **Settings** → move the **Context length** slider to **16k**.
   - **Every laptop uses exactly 16k**, so all laptops' agents behave the same. Never lower it: the screenshot agent needs it.
   - Can't find the slider? Tell the lead, who can set it another way.
2. **Open a command window:**
   - Windows: Start menu → type **PowerShell** → press Enter.
   - Mac: open **Terminal**.
3. **Check the version.** Type this and press Enter:
   ```
   ollama --version
   ```
   It must say **0.12.7 or higher**. If it's lower, reinstall Ollama from the website.
4. **Download the models.** Paste one line at a time and wait for each to finish. Each is about 3–6 GB, so use good Wi-Fi.

   **Agent runners** (all five: the agents in the plan use every one of them, so a laptop
   missing any model can't take those customers):
   ```
   ollama pull qwen3:8b
   ollama pull llama3.1:8b
   ollama pull qwen3-vl:8b
   ollama pull qwen3:4b
   ollama pull qwen3-vl:4b
   ```
   **Light agent runners:**
   ```
   ollama pull qwen3:4b
   ollama pull qwen3-vl:4b
   ```
5. **Test it:**
   ```
   ollama run qwen3:8b "Reply with just the word READY"
   ```
   (Light runners: use `qwen3:4b`.) It should end by printing **READY**. Then, straight away, type:
   ```
   ollama ps
   ```
   Look at the **PROCESSOR** column. **100% GPU** means you'll be fast. If it says CPU, it will work but slowly. Post what it says in the team chat.

---

## Step 4: Set up the project (once the lead says it's ready)

In PowerShell (or Terminal), go to the project folder and run the setup:

```
cd $HOME\Documents\GitHub\KYA
python kya.py setup
```

(On a Mac: `cd ~/Documents/GitHub/KYA`.)

This installs everything else, including the browser the bots and agents use. It takes about 10 minutes and finishes with **Setup OK**. Above that line it lists each AI model as `present` or `missing`: **post that list in the team chat**, because the lead uses it to decide which runs your laptop gets.

**Then build the fake bank's customers** (the same on every laptop, so nothing needs downloading):

```
python kya.py world write
python kya.py world check
```

The second command must say **The world files match the seed.** If it doesn't, tell the lead. Without these files your run plan is refused.

**Then copy the `.env` file the lead sends you** (privately, never in the team chat) into the KYA folder, next to `kya.py`. It holds the secret that hides device ids in the logs. Every laptop must use the same one, or your data can't be combined. Never post it or commit it.

If you see *"can't open file kya.py"*, you don't have the lead's latest version yet. In GitHub Desktop, click **Fetch origin**, then **Pull**, and try again.

---

## Step 5: Smoke test (5–20 minutes)

```
python kya.py smoke-test
```

This runs one bot and, for agent runners, one session of each AI agent. Then it prints a small table: what ran, whether it finished, and how many minutes each run took.

**Copy that table into the team chat.** The lead uses it to confirm your role and decide how many runs to give you.

---

## Step 6: Run your batch

1. **Get your run plan.** Download your file (`plan_laptop2.json` or `plan_laptop3.json`, the name the lead gave you) from the lead's shared folder. Save it in the folder `data\plans` inside KYA (make the folder if it isn't there). Don't open it: it contains the answers.
2. **Prepare the laptop:**
   - Plug in the charger.
   - Windows: Settings → System → Power → set **"When plugged in, put my device to sleep after"** to **Never**. Mac: System Settings → Battery/Energy → prevent sleeping when the display is off.
   - Close games, video calls and other heavy apps.
3. **Start the batch:**
   ```
   python kya.py run --plan data\plans\plan_laptop2.json
   ```
   It starts the fake bank, then runs the sessions one by one and prints a line after each, such as `37 of 360 runs done (R-00412, agent: done)`. `timed_out` is normal, and `error, tried again on the next start` means that run is retried when you next start the command. You can leave it overnight.
4. **Don't click or type in any browser window that opens.** The agents and bots are using those windows, and your clicks would ruin the data.
5. **If it stops** (an error, a restart, a power cut), run the **same command again**. It carries on from where it stopped.
6. **When it finishes,** it prints the counts and the line `outbox: data\runs\<your laptop>\outbox_<your laptop>.zip`. **Upload that zip** to the shared drive folder the lead gives you. Don't open, edit or rename anything inside it.

**Bot runners** follow Steps 4–6 only, with the same commands. Your plan simply contains bot runs.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `'python' is not recognized` | Python wasn't added to PATH. Reinstall Python and **tick "Add python.exe to PATH"**. |
| `'ollama' is not recognized` | Close PowerShell and open it again. If that doesn't work, reinstall Ollama. |
| `model not found` | Run `ollama pull <model name>` for the model it names. |
| Each run takes more than about 10 minutes | Close other apps and check `ollama ps` says GPU. Then tell the lead, who may switch you to smaller models or to bot runs. |
| "out of memory", or Ollama crashes | Lower the context length to 16k in Ollama's settings, or use the 4b models. Tell the lead. |
| Antivirus warns about "browser automation" | That's our own scripts controlling a browser. Allow it, and tell the lead if it's blocked. |
| The laptop went to sleep | Fix the power setting, then run the same command again. It resumes. |
| Anything else | Take a screenshot of the error and post it in the team chat. **Don't try to change the code.** |

---

## Rules (please read)

- **Never type real information** anywhere in the fake bank: no real names, phone numbers, account numbers, UPI IDs or passwords.
- **Don't touch the browser windows** while a batch is running.
- **Don't edit, rename or delete** anything in the `data` folder or the zip.
- **Failed runs are fine.** A real AI agent that gives up halfway is real data. Don't re-run them by hand.
- **Nothing costs money.** If anything asks you to pay or to enter an API key, stop and ask the lead.

---

## What you're running (so you can explain it if anyone asks)

| Name | What it is |
|---|---|
| **Page-code agent** (browser-use) | An AI that reads the web page's underlying code and clicks numbered buttons. |
| **Accessibility agent** (Playwright MCP) | An AI that reads the page the way a screen reader does, as a list of headings, buttons and boxes. |
| **Screenshot agent** (Midscene + Qwen3-VL) | An AI that only *looks* at screenshots and clicks on positions on the screen, like a person with a mouse. We keep it out of training on purpose, to test whether our system can spot an agent it has never seen. |
| **Bots** (Selenium, Playwright, plain HTTP) | Simple scripts with no AI that follow fixed steps, like the bots criminals use to try thousands of passwords. |

Some sessions are **honest** (an agent paying a bill it was allowed to pay). Others are **attacks** (an agent tricked by a fake review into paying a scammer). The plan file decides which, and labels every session automatically.

---

## For the lead: what the scripts must do so this guide stays true

These are requirements for PLAN steps 0.1, 2.1 and 2.4:

- **Platforms:** works on Windows (PowerShell) and Mac. No `make`. Error messages in plain English.
- **`python kya.py setup`:**
  - creates the virtual environment and installs the requirements;
  - runs `playwright install chromium`, plus the Node packages if Node is present;
  - checks the Ollama version (0.12.7 or newer) and which models are present;
  - prints **Setup OK**, or says exactly what's missing.
- **`python kya.py smoke-test`:** runs one bot and one run per agent mode the machine can handle, then prints a table: mode, model, finished yes/no, minutes.
- **`python kya.py run --plan <file>`:**
  - starts the bank locally and runs the plan in order;
  - shows progress, and **resumes** after a crash or restart;
  - writes logs and labels, plus machine info (CPU, GPU, Ollama version, model digests);
  - packs everything into `data/runs/<laptop>/outbox_<laptop>.zip`.
