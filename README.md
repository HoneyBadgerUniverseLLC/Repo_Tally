# Repo Tally

A desktop application for tracking GitHub repository statistics over time. Tracks personal, organization and collaborator repositories available to one GitHub login. Keeps a local SQLite history using GitHub CLI authentication, with no hosted analytics account required.

Try the demo: `python3 app.py demo`. For your own repositories, run `gh auth login`, then `python3 app.py`. Requires Python 3.10+ and Tk.

macOS is the primary tested desktop platform. Linux and Windows GUI qualification is ongoing.

[Downloads](https://github.com/HoneyBadgerUniverseLLC/Repo_Tally/releases) | [MIT license](LICENSE)

[Usage and reference](docs/USAGE.md)
