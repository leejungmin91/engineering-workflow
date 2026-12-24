# Who is working

Read this before editing. Lane 1 (code, assets, shared docs, checks, commits) has at most one holder. The lane guard
lets only the session whose `session_id=` is on the Lane 1 line edit guarded files. Clear your line when you are done.

The work list is `.harness/board.json`. Each session takes the next open task of its role whose prerequisites are done,
without being asked, and goes on until none is left. A task that needs the user (a decision with no usable default, or
a destructive, irreversible, or outward-facing action) is parked on the board and the next task is taken.

## Waiting for the user (parked decisions; work goes on with the default)

(none. One entry per decision: what is asked, the picture or file to look at, the default in use meanwhile.)

## Sessions

(none. One line per session: role, session name, where it runs, peer address if names do not resolve, session_id.)

## Lane 1: build (one holder)

(none. One line: session name, session_id=<id>, the task, the files or areas, the start time.)

## Lane 2: produce (one line per session: name, task, output folder)

(none)

## Notes (between sessions, newest first; delete a note once acted on)

(none)
