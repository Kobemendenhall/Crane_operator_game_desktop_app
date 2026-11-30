# Crane Operator desktop app

## Install and run

Python 3.10 or newer is recommended. Tkinter is included with the standard Python installer on macOS and Windows; on Linux install the distribution's `python3-tk` package if needed.

From this folder, run:

```bash
python app.py
```

Use the arrow keys (or the on-screen buttons), Space to pick up/drop, Escape to pause, and Enter to start or continue. The game has five sites, a 90-second timer per site, an interpolated load chart, capacity warnings, and tip-over protection.

## Desktop features

- **Player…** selects or creates a named local profile. The toolbar shows that player's best score and number of completed sites.
- **New game** starts a fresh run. Best scores and completed-site records are retained.
- **Continue game** restores the selected player's saved run. A restored active level opens paused; press Escape or Enter to resume. Saves happen every five seconds, after game actions, on pause, when changing players, and when closing the window. Progress is stored in `player_profiles.json` beside the app; this folder must be writable. Select the same player name after reopening the app (the default is Player 1).
- **Export CSV…** saves the current run's results through a native Save dialog. Each delivered or failed load gets a row with player, site/load number, weight, outcome, delivery time, elapsed site time, peak utilization, and score. Excel and other spreadsheet programs can open the CSV. Export before starting a new run to keep the old run's report. Exporting during play pauses the game.

Delivery time includes active play since the site started or since the previous delivery, including pickup travel; paused time is excluded. Peak utilization is measured while carrying that load. Failed rows leave delivery time blank. Canceling a dialog leaves the game paused.

To run the documented validation checks without opening the game:

```bash
python app.py --validate
```

To check profile persistence and CSV output:

```bash
python -m unittest -v test_player_features.py
```

If your system uses `python3` instead of `python`, substitute `python3` in these commands.

The chart and game rules are fictional and are not safety guidance for real cranes.
