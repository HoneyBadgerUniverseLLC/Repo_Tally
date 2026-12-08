# Reference

## Try it without signing in

Run `python3 app.py demo` for a self-contained synthetic portfolio with 60 days of data, charts, release comparisons and download counters. No GitHub account, network requests or permanent demo database. The setup window also offers this option.

## Getting started

Requirements: Python 3.10 or later with Tkinter, and GitHub CLI (gh). On Linux, install your distribution's Python Tk package if necessary.

1. Install GitHub CLI: https://cli.github.com/
2. Run `gh auth login` and sign in to the account that has access to your repositories.
3. Run `python3 app.py`.
4. Enter your GitHub username or select **Use current gh account**.
5. Select **Collect now**.

GitHub repository traffic requires sufficient repository access. A username alone cannot grant traffic access. Repo_Tally uses the active gh credentials; it does not store tokens. To switch accounts, use `gh auth switch`, then choose **Accounts** in Repo_Tally. Each account has a separate database.

## Daily collection

On macOS, run `python3 install_macos.py` to create an application launcher in your personal Applications folder. After setting up your account, enable daily collection with:

    python3 install_macos.py --daily --hour 7

This uses a user LaunchAgent, and requires a suitable logged-in session. Disable it with `python3 install_macos.py --disable-daily`. Reconfigure the job when changing accounts.

On Linux and Windows, use cron/systemd timers or Task Scheduler to run the following command daily, under the same user who authenticated gh:

    python3 /path/to/Repo_Tally/app.py collect --account YOUR_USERNAME

Linux and Windows packaging and end-to-end operation have not yet been tested.

## Data and limits

- GitHub traffic is rolling 14-day UTC data; older daily buckets are retained locally. Daily unique counts are not distinct people across multiple days.
- Stars, forks, watchers, open work, repository size and language are daily snapshots. They begin with the first collection.
- Commit counts describe observed default-branch commits by committer date, not all branches or personal contributions.
- Published releases include prereleases, but not drafts.
- Account events are bounded by GitHub's event feed and are not a complete activity log.
- Missing or partial API data should not be interpreted as zero.
- The application discovers repositories available through ownership, collaboration and organization membership under the authenticated account. It does not crawl arbitrary public repositories. Use the Owner, Public/Private and search filters for portfolio totals and charts. Repository IDs preserve history after transfers and renames. Repositories no longer returned by GitHub remain in the archive and can be shown with Include historical. Traffic may be unavailable where credentials lack permission. The traffic column shows the latest clone/view collection status; previously collected counts remain visible. Use python3 app.py discover --account YOUR_USERNAME to refresh inventory without fetching traffic. Owner filters use current ownership, including historical measurements of transferred repositories.
- Private repository metadata may appear in local files and exports. No data is uploaded by the application.

Data directories: macOS ~/Library/Application Support/Repo_Tally; Linux ~/.local/share/Repo_Tally (or XDG_DATA_HOME); Windows %LOCALAPPDATA%/Repo_Tally.

This is an independent project, not affiliated with GitHub.

## License

MIT. See [LICENSE](../LICENSE).

## Analysis

The dashboard keeps collection, date range, owner and visibility filters, repository search and the primary chart visible. Select a repository to inspect it; use All repositories to return to the portfolio. Other actions live under Options.

The Analysis tab compares the last seven completed UTC days with the preceding seven. Changes are shown only with complete daily coverage. For selected repositories it also compares traffic before and after releases, excluding the release date. These comparisons show associations, not proof that a release caused changes.

## Honey Badger Universe (optional)

Options > Honey Badger Universe includes:

- HB Continuum JSONL export and explicit preview/import using its structured log importer.
- HB Sentinel plain-text headline digest for manual analysis. No feed server is started.
- Local JSON snapshot manifest with a SHA-256 checksum for future HB Link interoperability. It is not a room protocol or an automatic transfer.

These exports exclude private repositories by default. No tokens, email, raw referrers or device addresses are included. Public repository traffic is still owner-accessible information; review exports before sharing. Nothing is transmitted automatically.

## Release downloads

The Downloads tab lists cumulative counters for uploaded release assets. The download chart shows the sum of nonnegative changes for matching asset IDs in adjacent successful daily snapshots. New assets establish a baseline; missing collection dates, deleted assets and counter resets are not interpreted as downloads. Counts are not installations or unique people. Source archives and external package stores are not included.

## Next steps

- Issue and pull request lifecycle, response times and CI health.
- Saved groups, comparisons, and release timeline overlays.
- Local anomaly detection with explicit coverage and explanations.
- Optional local Ollama summaries; ordinary analytics will remain AI-independent.
- Linux and Windows qualification; additional repository providers only after GitHub support is stable.

Cross-platform CI covers the headless analytics tests; graphical and live API operation outside macOS still needs qualification.

Run the synthetic analytics tests with `python3 -m unittest discover -s tests -v`.
