# Revit Family Renamer

A Streamlit prototype that renames Revit family files (`.rfa`) on disk by replacing spaces, dashes, and hyphens with underscores. Claude API reviews proposed renames and flags conflicts before you apply changes.

## Features

- Scan a folder for `.rfa` files (optionally including subfolders)
- Preview original vs. proposed filenames with per-file status
- Detect local collisions and target-exists conflicts
- Validate renames with Claude API (required before applying)
- Test Claude API connection from the sidebar
- Rename files in place in the original folder

## Rename rule

Characters replaced with `_`:

- Spaces
- Hyphen-minus (`-`)
- En-dash (`–`), em-dash (`—`), minus sign (`−`)

Example: `Door - Type A.rfa` → `Door_Type_A.rfa`

## Setup

1. **Python 3.10+** recommended.

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Configure your Anthropic API key:

   ```bash
   # Windows (Command Prompt or PowerShell)
   copy .env.example .env

   # macOS / Linux
   cp .env.example .env
   ```

   Edit `.env` and set your key:

   ```
   ANTHROPIC_API_KEY=sk-ant-your-key-here
   ```

4. Run the app from the project directory:

   ```bash
   streamlit run app.py
   ```

## Usage

1. Enter the folder path where your `.rfa` files are stored.
2. Optionally check **Include subfolders** to scan nested directories.
3. Click **Scan folder** to preview proposed renames.
4. (Optional) In the sidebar, click **Test Claude connection** to verify your API key.
5. Click **Validate with Claude** to get a summary and safety check. Applying renames is blocked until validation completes and Claude reports safe to apply.
6. Check **I have reviewed the preview and want to rename files in place.**
7. Click **Apply renames** to update filenames in place.

## Limitations

| Scenario | Behavior |
|----------|----------|
| Invalid / missing folder | Error shown; no scan |
| No `.rfa` files | Warning shown; nothing to apply |
| Name collision after normalization | Apply blocked (e.g. `A-B.rfa` and `A B.rfa` both become `A_B.rfa`) |
| Target file already exists | Apply blocked for that pair |
| Claude validation not run | Apply blocked |
| Claude reports not safe to apply | Apply blocked |
| Missing API key | Validation and apply blocked |
| File open/locked in Revit | OS rename error reported; remaining renames are not attempted |
| Internal RFA metadata | **Not changed** — only the filename on disk is updated |

When a renamed family is loaded fresh in Revit, the family name typically follows the `.rfa` filename.

## Project structure

```
app.py            Streamlit UI
renamer.py        Scan, normalize, collision detection, rename
claude_client.py  Anthropic API validation (claude-sonnet-4-6)
requirements.txt  Python dependencies
.env.example      API key template
LICENSE           MIT License
```

## Security

Never commit your `.env` file or API key. `.env` is listed in `.gitignore`.
