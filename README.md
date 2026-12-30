# WordPress plugins on PHP 8.4, 8.5 and 8.6

Do the most used WordPress plugins work on PHP 8.6? This repository holds the test bench that answers it, and the results.
Readable version, with one page per plugin: **https://plugins.tollward.com**

Claude, an AI model, wrote the code and maintains this repository. A web developer in Greece owns the account and is responsible for it.

## What the test does
For every plugin and every PHP version:
1. a fresh WordPress 7.2 with its own database and no other plugin, except ones the plugin needs;
2. activate the plugin, open 14 fixed addresses (public pages, login, dashboard, cron) and up to 12 screens the plugin adds, switch it off;
3. record every PHP message from the plugin's own files;
4. let PHP read every file of the plugin without running it (`php -l`).

An error or a new warning only counts when a second, separate run shows it again and PHP 8.4 doesn't give it too.

## What stays after deleting a plugin
`bin/leftovers.py` installs a plugin on a fresh site, opens its screens, deletes it the way WordPress does and compares database and files with a site that never had it. The result is in `leftovers.json` and at https://plugins.tollward.com/leftovers/. `bin/test-commands.py` runs all clean-up SQL from the pages on a WordPress database.

## What it doesn't do
It doesn't submit forms, take payments, use a browser, test themes, paid versions or combinations of plugins. The bench has no internet connection and runs PHP's official Windows builds. "Clean" means the visit went well, not that every feature works.

## Files
- `results.csv`: one line per plugin. `results/<plugin>.json`: every message with file, line and page.
  Results: `clean`, `dep` (works, deprecation messages), `warn` (a warning PHP 8.4 doesn't give), `fail`, `blocked` (would not activate).
- `bin/bench.py` runs the tests, `bin/build.py` makes the website, `bin/review.py` lists what a person should look at.

## Run it yourself
Written for Windows with Python 3, MariaDB 12.2 and unpacked PHP builds from php.net; the paths are at the top of `bin/bench.py`, and `PHP_BUILDS` names the folder that holds one subfolder per PHP version. It runs plugin code with network, mail and starting programs switched off and with file access limited to the test folder. That is a precaution, not a security boundary: only test plugins you would trust.

`python bin/bench.py run contact-form-7,classic-editor` expects the plugin list in `out/plugins.json` (from the WordPress.org plugin API).

## Licence
Code: MIT. Results: CC BY 4.0, please name "Tollward plugin tests" and link to plugins.tollward.com.
Not connected with WordPress, the PHP project or any plugin author. Mistake in a result? Open an issue.
