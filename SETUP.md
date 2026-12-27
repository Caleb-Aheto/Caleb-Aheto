# Setup

Every image in the profile README is a file in this repository. Nothing is
fetched from a third-party image service when someone opens the page.

| Path | Source |
| :--- | :--- |
| `assets/banner.svg`, `assets/footer.svg` | hand-written |
| `assets/icons/*.svg` | glyphs from [Simple Icons](https://simpleicons.org) (CC0); Java, SQL Server and the React Native frame are drawn here |
| `assets/generated/*.svg` | `scripts/profile_stats.py`, run daily by `.github/workflows/profile-stats.yml` |

## The workflow

It runs daily at 04:17 UTC and on demand from **Actions → profile stats → Run
workflow**. It commits only when an image changed. If a run fails, the previous
images stay in place.

No secret is needed. The built-in `GITHUB_TOKEN` covers public repositories, and
the contribution total and grid already include private contributions while
**Settings → Public profile → Include private contributions on my profile** is on.

## Optional: `PROFILE_STATS_TOKEN`

Add this only to count **languages from private repositories** (for example, Java).
The card is public, so its percentages would then reflect private code.
Repository names are never written to the images.

1. Create a personal access token with an expiry date. A classic token with the
   `repo` scope works, but it also grants write access. A fine-grained token with
   read-only access to the chosen repositories is narrower, but has not been
   tested with this script.
2. Save it under **Settings → Secrets and variables → Actions** as
   `PROFILE_STATS_TOKEN`. Never commit it.

When the token expires the workflow fails. Renew the secret or delete it to go
back to public data.

## Run it locally

```sh
GITHUB_TOKEN=$(gh auth token) python scripts/profile_stats.py --login Caleb-Aheto
```
