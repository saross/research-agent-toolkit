---
description: Set up an annotated bibliography for a paper, by asking about the paper and its sources
argument-hint: "[folder]"
---

# Set up an annotated bibliography

Write the settings file `annotated-bibliography.toml` for the user's paper, with them.

The folder: $ARGUMENTS

If none is given, use the current folder. If it already has an `annotated-bibliography.toml`, show
what it says, ask what to change, and change only that.

## 1. Look before asking

Look for what the folder can tell you: a `.bib` file; a draft of the paper, or a plan or abstract;
folders of PDFs. Read the draft or plan if there is one.

## 2. Settle the settings

Read `${CLAUDE_PLUGIN_ROOT}/templates/annotated-bibliography.toml`. Its comments say what each
setting is for. Then put to the user, in one message, what you propose for:

1. **The BibTeX file.** Every entry in it gets an entry in the bibliography. If they want a few
   sources only, offer to copy those into a new file.
2. **The sources:** a folder of PDFs named by citekey, or a Zotero collection.
3. **The paper's description.** Draft it from what you read, 100 to 250 words: the question, the
   argument, the evidence and method, and what is still open. **This matters most.** The agents
   judge every source by it, and know nothing else of the paper. Without a draft to go by, ask.
4. **The clusters:** 3 to 8 groups that the sources fall into.
5. **The paper's authors,** and the language to write in.

Don't guess at the paper's argument to fill a gap: ask. Wait for the user's answer.

## 3. Write and test

Write the file from the template, with the answers in place and the comments kept. Then run:

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/annobib" --project "FOLDER" prepare
```

It finds every source, takes its text out, and says whether the text is fit to work from. Nothing
here uses a language model. Show the user:

- how many sources are ready;
- each one that is `missing`, with the reason, and what would put it right. Where a source has more
  than one file, ask which is the paper itself, and name it under `[sources.files]`;
- each one that is `unreadable`. These are mostly scans, and a better copy is the best remedy. If
  Tesseract is installed, `annobib scan CITEKEY` can read one, with errors.

Finish by saying that `/annotated-bibliography:run` starts the work.

## Notes

- Working files go in `_work` inside the output folder. They hold the sources' full text, which is
  under copyright, so that folder keeps itself out of Git. The entries themselves quote a few
  sentences from each source.
- The helper needs `uv`, and says how to get it if it is missing.
- The agents work through the plugin's own tools, which `/mcp` lists as `annobib`. In a session that
  asks before each tool, the user can allow `mcp__plugin_annotated-bibliography_annobib__*` once.
