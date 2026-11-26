# MealScan

MealScan searches the supplied Ministry of Food and Drug Safety (MFDS) catalog, lets you add foods to a meal, adjust portions, and totals calories and macronutrients in the browser.

## Open the app

Open `index.html` in a recent Chrome or Edge browser. The catalog is bundled in `foods-data.js`, so no Node server, API key, network connection, or account is needed. The first load decompresses and prepares 354,551 food and product records in the browser and may take a moment.

## Nutrition data

The catalog combines the supplied workbooks: processed foods (329,378 records), health functional foods (5,556 records), and general foods (19,617 records). MealScan uses each source record's serving basis and scales nutrient values when possible. Product data and serving definitions can vary; check package labels for exact values.

## Rebuild the catalog

Place the three source workbooks in the Downloads folder with their original filenames, then run `python build_food_db.py`. This regenerates both `data/foods.json` and the browser bundle `foods-data.js`.
