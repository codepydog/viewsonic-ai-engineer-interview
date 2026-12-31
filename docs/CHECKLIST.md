# Assignment checklist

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

## [ARCHITECTURE.md](../ARCHITECTURE.md)

- [x] Diagram all components and data flows from the web page to the database and Gemini.
- [x] Explain each design decision, its benefits and two alternatives with reasons for rejecting each.
- [x] Cover slow, unavailable or rate-limited Gemini, database outages and invalid input. Include a short production pre-mortem with preventive actions.
- [x] Report measured latency by stage for one request and explain how to reduce it.
- [x] Identify the first bottleneck at 100× load, required changes and how to deploy on AWS.

## [README.md](../README.md)

- [x] Explain what the system does.
- [x] Document setup and the single startup command.
- [x] Provide two or three sample questions.

## Submission

- [ ] Provide a public GitHub repository with working code, README.md and ARCHITECTURE.md.
- [ ] Reply to the original email with the repository link within seven days.
