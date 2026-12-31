# Assignment Requirements Checklist

The assignment asks for a Gemini assistant that answers questions using at least 20 public documents. It leaves the topic open. This project focuses on ViewSonic product questions.

Verified locally with Docker Compose, Gemini 3.5 Flash-Lite and 247 public ENERGY STAR certification records for ViewSonic products. The private repository includes the demo collection. Confirm redistribution terms before publishing.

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
- [x] Bundle 247 public ENERGY STAR records and their source index.
- [x] Verify a [fresh GitHub clone](experiments.md#clean-checkout-test) with Docker Compose and an externally supplied test key. Check all three README questions and restore both citations after reload.

## System design questions

Reviewed against [ARCHITECTURE.md](../ARCHITECTURE.md) and the local implementation. The AWS deployment and 100× load test are proposals.

- [x] **Diagram**. How does data flow between the web page, backend, database and Gemini?
- [x] **Decisions**. Why choose this database, model, framework and retrieval method? What does each choice gain, and why reject two alternatives for each?
- [x] **Failure cases**. How does the system handle slow, unavailable or rate-limited Gemini, database outages and invalid input? Which production failures are most likely, and how can they be prevented?
- [x] **Latency**. How much time did each stage of a measured request take? What would reduce the delay?
- [x] **Scale**. What breaks first at 100 times the load? What would change, and how would the system run on AWS?

## [README.md](../README.md)

- [x] Explain what the system does.
- [x] Document setup and the single startup command.
- [x] Provide two or three sample questions.

## Submission

- [ ] Confirm redistribution terms before making the repository public.
- [ ] Provide a public GitHub repository with working code, README.md and ARCHITECTURE.md.
- [ ] Reply to the original email with the repository link within seven days.
