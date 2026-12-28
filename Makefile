

# L2C build commands. Run from the project root with the venv active.
# Recipe lines start with ">" instead of a TAB, so copy-paste can't break them.
.RECIPEPREFIX = >
.DEFAULT_GOAL := help
COMPOSE = docker compose --env-file .env -f infra/docker-compose.yml

.PHONY: help up migrate seed demo down psql test reconcile ingest eval-ingest eval-extract read-message eval-llm eval-llm-weak choose-prompt eval-llm-gold eval-llm-coupling draft-questions read-leads quotes approvals whole-path eval-quotes

help:
> @echo make demo    - start Postgres, create tables, load and verify all 51 CSVs
> @echo make up      - start Postgres and wait until it is healthy
> @echo make migrate - apply database migrations
> @echo make seed    - load the dataset and check row counts
> @echo make ingest  - pull the leads, decide on each one, save the work queue
> @echo make psql    - open a SQL prompt inside the database
> @echo make down    - stop Postgres, data is kept
> @echo make test    - run tests, pricing and quote code must stay at 100 percent coverage
> @echo make reconcile - re-price the historical quote lines
> @echo make eval-ingest - grade every Phase 3 step and write the report
> @echo make eval-extract - grade how well buyer messages are read, no LLM yet
> @echo make eval-llm - compare plain code, the LLM and a mix on the practice messages, about 3 cents
> @echo make eval-llm-weak - 14 messages on the rules the last prompt broke, old prompt against new, about 2 cents
> @echo make choose-prompt - the prompt in use against the newest one, 64 messages three times each, about 16 cents and 10 minutes
> @echo make eval-llm-gold - the same on 100 synthetic messages, about 5 cents
> @echo make eval-llm-coupling - the same on every synthetic message with a socket weld coupling, about 2 cents
> @echo make read-message - follow one message through the reader to the next step and the draft question
> @echo make read-leads - the LLM reads the 20 best leads, each only once, and the next step is saved, about 1 cent
> @echo make quotes - a quote draft for every ready lead, each one waits for a person, nothing is sent
> @echo make approvals - which drafts wait for whom
> @echo make whole-path - follow one lead from the buyer words to the quote page
> @echo make eval-quotes - check the quote prices against old quotes and invoices, and write the report
> @echo make draft-questions - the question L2C would ask for each practice message, free, nothing is sent

up:
> $(COMPOSE) up -d --wait

migrate: up
> alembic upgrade head

seed: migrate
> python data/seed.py

demo: seed
> @echo Demo ready: 51 tables loaded and verified.

down:
> $(COMPOSE) down

psql:
> docker exec -it l2c-postgres psql -U l2c -d l2c

test:
> python -m pytest --cov=core/pricing --cov=core/quotes --cov-report=term-missing --cov-fail-under=100

reconcile: up
> python -m evals.reconcile_pricing

ingest: migrate
> python -m apps.ingest

eval-ingest:
> python -m evals.eval_ingest

eval-extract:
> python -m evals.eval_requirements

read-message:
> python -m apps.read_message

eval-llm:
> python -m evals.eval_llm practice

eval-llm-weak:
> python -m evals.eval_llm weak

choose-prompt:
> python -m evals.choose_prompt

eval-llm-gold:
> python -m evals.eval_llm gold

eval-llm-coupling:
> python -m evals.eval_llm coupling

draft-questions:
> python -m evals.draft_questions

read-leads: migrate
> python -m apps.read_leads

quotes: migrate
> python -m apps.quotes make

approvals:
> python -m apps.quotes list

whole-path:
> python -m apps.whole_path

eval-quotes:
> python -m evals.eval_quotes
