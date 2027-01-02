# Alibi privacy

Alibi runs on your computer. By default nothing is sent to Alibi's author or to any Alibi server.

## What stays on your computer

The run record (`.alibi/` in your project), the review page, your settings (`~/.alibi/`) and your sign-in.

## What your reviewers receive

A review starts the reviewer tools you chose (Claude Code, Codex, Antigravity, or your own command) under
your own accounts. Each one receives the task, the code changes and the recorded steps, under that company's
own terms. Alibi never sees your keys or logins for them.

## Project Runs

Nothing is sent until you sign in with GitHub. Once you do, each review is saved to Alibi's database, hosted by
Supabase, until you sign out or turn Project Runs off in Alibi's settings:

- the task, your answers to Alibi's questions, the verdict, goals and flags;
- the review page, which includes the agent's code changes and the commands it ran. What those commands
  printed is removed from the page before upload, though a reviewer's notes may quote a line of it;
- the project's folder name (not its full path), the tool used and the reviewers' names;
- your GitHub user name, email address and account ID, which Supabase keeps with your sign-in.

Runs are used only to show you your Project Runs page. They are not sold, shared, or used to train models.
Alibi's author can technically read what is stored in the database and does so only to keep the service
working. Anyone you give a project's key to can see, add and delete that project's runs.

Each project keeps its newest 500 runs. You can delete any run from the Project Runs page. To have
everything tied to your account deleted, email realaaronfan@gmail.com or open an issue at
https://github.com/AaronFan5/alibi/issues.

You can instead point Alibi at your own Supabase project, in which case nothing reaches Alibi's database.

## Other network use

Alibi's pages load their fonts from Google Fonts. Alibi has no analytics or tracking.

## Changes and contact

Changes to this page are made in this repository. Questions: realaaronfan@gmail.com or https://github.com/AaronFan5/alibi/issues
