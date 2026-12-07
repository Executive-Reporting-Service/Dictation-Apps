<p align="center">
  <img src="docs/images/installer-art.png" alt="ERS Dictate and Whiskers" width="560">
</p>

<h1 align="center">ERS Dictate &nbsp;·&nbsp; Whiskers</h1>
<p align="center"><b>Talk instead of type.</b> Two voice apps for Windows that run entirely on your PC.<br>
No cloud, no subscription, no graphics card needed.</p>

<p align="center">
  <a href="../../releases/latest"><b>⬇ Download the latest installers</b></a>
  &nbsp;·&nbsp; <a href="#-getting-started">Getting started</a>
  &nbsp;·&nbsp; <a href="#-modes">Modes</a>
  &nbsp;·&nbsp; <a href="#-questions">Questions</a>
</p>

---

## Which app is for me?

<table>
<tr>
<td width="50%" valign="top">

### 🎙 ERS Dictate
**For Executive Reporting Service office staff.**

Dictate into any program, and turn a few spoken sentences into an email, a reply, meeting notes, a to-do list, a job request or a ready-to-paste AI prompt.

**Installer:** `ERS-Dictate-Setup.exe`

</td>
<td width="50%" valign="top">

### 🐱 Whiskers
**For CJPaws, the cat rescue nonprofit.**

Talk to your computer, and turn your ideas into cat stories, adoption profiles, social posts and thank-you notes.

**Installer:** `Whiskers-Setup.exe`

</td>
</tr>
</table>

<p align="center"><img src="docs/images/ers-email.png" alt="ERS Dictate writing an email" width="820"></p>
<p align="center"><i>ERS Dictate: say what you need, get a finished email.</i></p>

<p align="center"><img src="docs/images/whiskers-story.png" alt="Whiskers writing a cat story" width="820"></p>
<p align="center"><i>Whiskers: describe a cat and what happens, get a story saved to your Story library.</i></p>

---

## 🚀 Getting started

### 1. Install

Double-click the installer. You don't need admin rights. The wizard walks you through everything:

```mermaid
flowchart LR
    A([👋 Welcome]) --> B[📄 Licence]
    B --> C[💻 Your PC<br/><small>checks memory,<br/>graphics card, NPU</small>]
    C --> D[🎚 Speech models<br/><small>best one pre-ticked</small>]
    D --> E[✍ Writing assistant<br/><small>optional</small>]
    E --> F[⬇ Download<br/><small>progress bars</small>]
    F --> G[⚙ Set up<br/><small>progress bar</small>]
    G --> H([✅ Start the app])
```

> ⏱ Allow **5 to 20 minutes**, depending on your internet speed. You can keep working while it installs.

### 2. Talk

| | |
|---|---|
| **1.** Pick a **mode** on the left | Dictate, Email, Cat story... |
| **2.** Click **🎙 Start talking**, or press **Ctrl + Alt + Space** from any app | The hotkey works even when the app is minimized |
| **3.** Speak naturally, then click **■ Stop** or press the hotkey again | |
| **4.** Your text is typed, copied, shown or saved, depending on the mode | Use **Copy**, **Type into last app** or **Save** to send it elsewhere |

### 3. Speak like you'd dictate to a person

| Say | You get |
|---|---|
| "comma", "period", "question mark" | `,` `.` `?` |
| "new line", "new paragraph" | a line break or a blank line |
| "bullet point" | `- ` |
| "scratch that" | deletes the last sentence |
| "send it" *(at the end)* | types the text and presses **Enter** |
| "copy that" *(at the end)* | copies the result instead of typing it |
| um, uh, er | removed automatically |

---

## 🧭 Modes

```mermaid
flowchart LR
    M([🎙 Your voice]) --> B[Bark speech model<br/><small>on your PC</small>]
    B --> C[Clean-up<br/><small>punctuation, fillers,<br/>your word list</small>]
    C --> D{Mode}
    D -->|Dictate| T[⌨ Typed into your app]
    D -->|Email, Story...| W[✍ Writing assistant<br/><small>on your PC</small>]
    W --> R[📋 Copied · 🪟 Shown · 📚 Saved]
```

<table>
<tr><th>ERS Dictate</th><th>Whiskers</th></tr>
<tr><td valign="top">

| Mode | What you get |
|---|---|
| 🎙 **Dictate** | Your words typed into any program |
| ✉ **Email** | A full email with a subject line |
| ↩ **Reply to email** | Copy an email, say your answer, get a reply |
| ✨ **AI prompt builder** | A structured prompt for Claude, Copilot or ChatGPT, copied for you |
| 💬 **Teams message** | A short, friendly chat message |
| 📝 **Meeting notes** | Summary, decisions, action items |
| ☑ **To-do list** | A clean checklist |
| 📅 **Job request note** | A structured scheduling request, with missing details flagged |
| 🪄 **Polish my words** | Your rough wording, cleaned up |

</td><td valign="top">

| Mode | What you get |
|---|---|
| 🎙 **Dictate** | Your words typed into any program |
| 🐱 **Cat story** | A complete story, saved to your library |
| 📖 **Continue a story** | The next chapter |
| 🏡 **Adoption profile** | A listing for the website or Petfinder |
| 📣 **Social post** | A caption with hashtags, copied for you |
| 💌 **Thank-you note** | For donors, volunteers and adopters |
| ✉ **Email** | For fosters, vets and partners |
| 🪄 **Fix my writing** | Your rough wording, cleaned up |

</td></tr>
</table>

<p align="center"><img src="docs/images/ers-prompt.png" alt="AI prompt builder" width="760"></p>
<p align="center"><i>AI prompt builder: ramble about what you want, get a clean prompt on your clipboard.</i></p>

---

## 💻 Works on any Windows PC

Setup looks at your computer and chooses for you. You can always change it later.

```mermaid
flowchart TD
    S{What does<br/>this PC have?} -->|NVIDIA RTX 30-series or newer| P[⭐ Bark Pro<br/>on the graphics card<br/><small>most accurate</small>]
    S -->|Older NVIDIA card| G[Bark Clean<br/>on the graphics card]
    S -->|No graphics card,<br/>12 GB+ memory| C[Bark Clean<br/>on the processor]
    S -->|No graphics card,<br/>under 12 GB| B[Bark 3.0<br/>on the processor<br/><small>smallest</small>]
```

| Speech model | Size | Best for |
|---|---|---|
| Bark 3.0 | 163 MB | Any PC, including older laptops |
| Bark 3.0 Plus | 180 MB | Better accuracy, still small |
| Bark 3.0 Clean | ~165 MB | Dictation: leaves out "um" and "uh" |
| Bark 3.0 Pro | 1.25 GB | Highest accuracy, best with an NVIDIA RTX card |

- **No graphics card?** No problem. Everything runs on the processor.
- **Graphics card stops working?** The app switches to the processor by itself.
- **AI chip (NPU)?** Setup spots it, but Bark can't use NPUs on Windows yet.

### ⬇ Models window

Click **⬇ Models** at the top of the app to add, repair or remove speech models and the writing assistant. It opens by itself the first time if no model is installed.

<p align="center"><img src="docs/images/models-window.png" alt="Models window" width="620"></p>

---

## ✍ Writing assistant

The writing modes use small AI models that run **on your PC** (through Ollama). Each mode uses the model that suits it best:

```mermaid
flowchart LR
    O[✉ Email · ↩ Reply · ✨ Prompt<br/>📝 Notes · ☑ To-do · 📅 Job request] --> P[Phi-4 mini<br/><small>follows instructions precisely</small>]
    C[🐱 Story · 📖 Continue · 📣 Social post<br/>💌 Thank-you · 🏡 Adoption profile] --> G[Gemma 3 4B<br/><small>most natural writing</small>]
    P --> H[🧹 Make it sound human]
    G --> H
    H --> R([Your result])
```

| Your PC | Emails, prompts, notes | Stories, posts, letters | Download |
|---|---|---|---|
| 16 GB+ memory, or a graphics card with 6 GB+ | **Phi-4 mini** | **Gemma 3 4B** | about 6 GB |
| 8 to 16 GB, processor only | **Gemma 3 1B** | **Gemma 3 1B** | about 0.8 GB |
| Under 8 GB | Simple templates | Simple templates | none |

**🧹 Make it sound human.** Every result goes through a clean-up step that removes the phrases that make writing sound like AI wrote it: "I hope this email finds you well", "feel free to reach out", "leverage", "seamless", em dashes and so on. The AI prompt builder skips this step, since its output is meant for another AI. You can turn it off in **⚙ Settings**.

You can pick different models in **⚙ Settings**, for example Llama 3.2 3B as an all-rounder.

---

## ⚙ Settings

Click **⚙ Settings** to change:
- **Speech model** and **Run on** (Automatic, graphics card or processor)
- **Hotkey** (default **Ctrl + Alt + Space**)
- **Microphone**
- **Word list**: teach it names it gets wrong, one per line, e.g. `reporter base => ReporterBase`
- **Writing models** for office writing and creative writing, and **Make it sound human**
- Clean-up options (fillers, spoken punctuation, voice commands)

<p align="center"><img src="docs/images/settings-window.png" alt="Settings window" width="600"></p>

---

## ❓ Questions

<details><summary><b>Does my voice go to the internet?</b></summary>

No. Speech recognition and the writing assistant both run on your PC. Internet is only used to download models during setup.
</details>

<details><summary><b>The writing is slow on my PC.</b></summary>

In **⚙ Settings**, switch both writing models to **Gemma 3 1B**. It's the fastest on a processor, then download it in **⬇ Models**.
</details>

<details><summary><b>The writing modes give me a template instead of a full email or story.</b></summary>

The writing assistant isn't installed or running. Open **⬇ Models** and download it, or run the installer again and tick **Writing assistant**. It needs at least 8 GB of memory.
</details>

<details><summary><b>It says "No speech model yet".</b></summary>

Click **⬇ Models** and download the recommended model.
</details>

<details><summary><b>The hotkey doesn't work.</b></summary>

Another program may already use **Ctrl + Alt + Space**. Choose a different one in **⚙ Settings**, e.g. `<f9>`.
</details>

<details><summary><b>Where are my stories saved? (Whiskers)</b></summary>

In **Documents\Whiskers Stories**, as plain text files. The **📚 Story library** tab shows them too.
</details>

<details><summary><b>Can I use this for client transcripts?</b></summary>

No. The Bark speech models are licensed for **non-commercial use** (CC BY-NC 4.0). ERS Dictate is for internal office tasks only, not billed client work. For anything else, a commercial licence is available from license@conway.tech.
</details>

---

<p align="center"><sub>Speech recognition: Underdog Bark 3.0 by Conway Research (CC BY-NC 4.0), based on NVIDIA Parakeet (CC BY 4.0) · Writing assistant: Ollama with Phi-4 mini (MIT) and Gemma 3 (Gemma Terms of Use)<br>
For developers: <a href="docs/DEVELOPING.md">building and customising</a></sub></p>
