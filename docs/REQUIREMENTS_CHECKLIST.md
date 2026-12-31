# Assignment Requirements Checklist

The assignment asks for a Gemini assistant that answers questions using at least 20 public documents. It leaves the topic open. This project focuses on ViewSonic product questions.

Verified locally with Docker Compose, Gemini 3.5 Flash-Lite and 247 public ENERGY STAR certification records for ViewSonic products. The local `documents/` folder is excluded from Git. Submission still requires a distributable collection and a clean checkout test.

## Working application

- [x] Use at least 20 public documents locally.
- [x] Provide a web page for asking questions and reading answers.
- [x] Implement a backend service and database.
- [x] Generate answers with Gemini based on the documents.
- [x] Display the original supporting passages.
- [x] Clearly state when the documents do not contain the answer.

## Configuration and launch

- [x] Read GEMINI_API_KEY from the environment, include .env.example and never commit a real key.
- [x] Run everything except Gemini locally, without additional accounts or keys.
- [x] Start the local application with Docker Compose and the prepared documents. Verify a follow-up and both citations after reloading the browser.
- [ ] Verify startup from a fresh checkout with a bundled document collection and a reviewer-supplied key.

## System design questions

Check each item after the current version of the corresponding section in [ARCHITECTURE.md](../ARCHITECTURE.md) has been reviewed and approved.

- [ ] **Diagram**. How does data flow between the web page, backend, database and Gemini?
- [ ] **Decisions**. Why choose this database, model, framework and retrieval method? What does each choice gain, and why reject two alternatives for each?
- [ ] **Failure cases**. How does the system handle slow, unavailable or rate-limited Gemini, database outages and invalid input? Which production failures are most likely, and how can they be prevented?
- [ ] **Latency**. How much time did each stage of a measured request take? What would reduce the delay?
- [ ] **Scale**. What breaks first at 100 times the load? What would change, and how would the system run on AWS?

## [README.md](../README.md)

- [x] Explain what the system does.
- [x] Document setup and the single startup command.
- [x] Provide two or three sample questions.

## Submission

- [ ] Provide a public GitHub repository with working code, README.md and ARCHITECTURE.md.
- [ ] Reply to the original email with the repository link within seven days.
