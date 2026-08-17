# Project AGENTS.md Standard

Keep a project `AGENTS.md` short and factual. Add it only when the repository has durable facts that an agent cannot infer safely from nearby code.

## Purpose

State what the project is and its current scope in one to three sentences.

## Architecture

List only important source-of-truth paths and ownership boundaries. Name the command or package that owns each major behavior.

## Invariants

Record domain, data, security, compatibility, determinism, or asset rules that a correct change must preserve.

## Validation

List real project commands and when to use them. Do not copy the universal validation ladder.

## Data / Sources

For data-heavy projects, name provenance registries, source timestamps, schemas, and factual-versus-synthetic boundaries.

## Project hazards

Record only non-obvious risks: generated files, migration order, local services, fragile paths, or required manual checks.

## Current source of truth

Name the active handoff or state file for unfinished work. Do not store conversation dumps or generic AI rules here.

Do not copy README prose, universal anti-slop rules, model advice, or one-off task instructions. Verify every command and path before recording it.
