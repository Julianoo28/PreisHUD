"""Den Semikolon-CSV-Katalog als PreisHUD-Preisliste exportieren."""
import csv
from decimal import Decimal
import json
import os
import re
import sys
import tempfile
from pathlib import Path


def export(source, target):
    entries = []
    seen = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, delimiter=";")
        if not {"Katalogname", "Einzelpreis", "Itemdaten"} <= set(rows.fieldnames or []):
            raise ValueError("Spalten Katalogname, Einzelpreis und Itemdaten fehlen oder CSV-Trenner ist kein Semikolon.")
        for row in rows:
            title = row["Katalogname"]
            price = (row["Einzelpreis"] or "").strip()
            if not price:
                continue
            if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]{1,2})?", price):
                raise ValueError(f"{title}: Preis bitte wie 1250 oder 1.250,50 eingeben.")
            price = price.replace(".", "").replace(",", ".")
            amount = Decimal(price)
            if amount > 10**15:
                raise ValueError(f"{title}: Preis zu hoch.")
            try:
                item = json.loads(row["Itemdaten"] or "")
                if not isinstance(item, dict) or set(item) != {"id", "name", "lore"}:
                    raise ValueError()
                if not isinstance(item["id"], str) or not re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", item["id"]):
                    raise ValueError()
                if not isinstance(item["name"], str) or not isinstance(item["lore"], list) or not all(isinstance(s, str) for s in item["lore"]):
                    raise ValueError()
            except ValueError:
                raise ValueError(f"{title}: Itemdaten erneut mit /preishud kopieren erfassen.") from None
            lore = item["lore"]
            if lore and re.fullmatch(r"(?=.*[a-zA-Z])(?=.*[0-9])[a-zA-Z0-9]{16}", lore[-1]):
                lore.pop()
            for line in lore:
                if "{{" in line:
                    rule = re.fullmatch(r"[^{]*\{\{(?:text|zahl|([0-9]{1,15})-([0-9]{1,15}))\}\}[^{}]*",line)
                    if not rule or (rule[1] and int(rule[1]) > int(rule[2])):
                        raise ValueError(f"{title}: Variantenregel prüfen.")
            key = (item["id"], item["name"], tuple(item["lore"]))
            if key in seen:
                raise ValueError(f"Gleiche Itemdaten bei „{seen[key]}“ und „{title}“. Bitte Zuordnung prüfen.")
            seen[key] = title
            # Keep the decimal exact when embedding the JSON number.
            entries.append(json.dumps(item, ensure_ascii=False)[:-1] + ', "price": ' + format(amount, "f") + "}")
    data = ('{"items":[\n' + ",\n".join(entries) + '\n]}\n').encode()
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("Preisliste überschreitet das Limit von 2 MiB.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        path = Path(temp.name)
    try:
        path.write_bytes(data)
        os.replace(path, target)
    finally:
        path.unlink(missing_ok=True)
    return len(entries)


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    try:
        count = export(base / "Preiskatalog.csv", base / "preise.json")
        print(f"{count} Einträge nach preise.json exportiert.")
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"Export fehlgeschlagen: {error}")
