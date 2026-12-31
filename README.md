# ViewSonic Q&A

Ask about a ViewSonic product and verify the answer against the original document. If the assistant cannot find supporting evidence, it says so.

## Quick start

The demo uses 247 display records. On a fresh checkout, [prepare the documents](docs/documents.md) first. The `documents/` folder is excluded from Git.

Copy `.env.example` to `.env`, set `GEMINI_API_KEY` with your [Gemini API key](https://aistudio.google.com/apikey), then run the following command.

```sh
docker compose up
```

Open [localhost:8000](http://localhost:8000). For a temporary key, open **Settings → Model** or type `/model`, paste your key and select **Save**. Refresh to clear it.

## Try it

1. Ask “What is the native resolution of the ViewSonic VP2768A?” and press **Enter**.
2. In the same chat, ask “What is its maximum USB-C power delivery in watts?”
3. Under **Sources**, read the quoted passage and select **Open source document** to verify it.
4. Select **New chat** and ask “What is the warranty period for my VP2768A?” The demo records contain no warranty terms. Reopen the first conversation under **Recent chats**.

## Architecture

![The web interface sends questions to a local agent that uses Gemini, SQLite and a document search tool.](assets/architecture.png)

Gemini guides the agent’s search through local files. SQLite stores the document catalog and chat history. Before showing an answer, the backend checks each citation and extracts the original text from the file.

[Architecture and design decisions](ARCHITECTURE.md) · [Benchmarks](benchmarks/README.md) · [Documents](docs/documents.md) · [Development and testing](docs/development.md)
