#!/usr/bin/env python3
"""Convert a reference quote to the starter's designation,quantity CSV."""

import csv
import sys
from decimal import Decimal, DecimalException, MAX_EMAX, MIN_EMIN, localcontext


REQUIRED_COLUMNS = ("drawing_ref", "quantity", "line_type")
SELECTED_TYPES = {"item", "item (non-stock)"}


class ValidationError(Exception):
    pass


def add_exact(left, right):
    """Avoid Decimal's default precision rounding when adding quoted quantities."""
    if left.is_zero():
        return right
    if right.is_zero():
        return left
    minimum_exponent = min(left.as_tuple().exponent, right.as_tuple().exponent)
    maximum_adjusted = max(left.adjusted(), right.adjusted())
    with localcontext() as context:
        context.prec = max(1, maximum_adjusted - minimum_exponent + 2)
        context.Emax = MAX_EMAX
        context.Emin = MIN_EMIN
        return left + right


def format_quantity(value):
    if value.is_zero():
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def read_reference(path):
    totals = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            header = next(reader)
        except StopIteration:
            raise ValidationError("Input is empty; a CSV header is required.") from None

        missing = [name for name in REQUIRED_COLUMNS if name not in header]
        if missing:
            raise ValidationError("Missing required CSV columns: " + ", ".join(missing))
        duplicates = [name for name in REQUIRED_COLUMNS if header.count(name) > 1]
        if duplicates:
            raise ValidationError("Duplicate required CSV columns: " + ", ".join(duplicates))

        positions = {name: header.index(name) for name in REQUIRED_COLUMNS}
        for row_number, row in enumerate(reader, start=2):
            def field(name):
                index = positions[name]
                return row[index] if index < len(row) else ""

            if field("line_type").strip() not in SELECTED_TYPES:
                continue
            designation = field("drawing_ref").strip()
            if not designation:
                continue
            raw_quantity = field("quantity").strip()
            try:
                if not raw_quantity:
                    raise ValueError("blank quantity")
                quantity = Decimal(raw_quantity)
                if not quantity.is_finite() or quantity < 0:
                    raise ValueError("quantity must be finite and nonnegative")
            except (DecimalException, ValueError):
                raise ValidationError(
                    f"Invalid quantity at CSV row {row_number}: {raw_quantity!r}; "
                    "expected a finite, nonnegative decimal."
                ) from None
            try:
                totals[designation] = add_exact(totals.get(designation, Decimal(0)), quantity)
            except (DecimalException, ValueError, OverflowError) as exc:
                raise ValidationError(
                    f"Cannot aggregate quantity at CSV row {row_number}: {exc}"
                ) from exc

    return [(designation, format_quantity(totals[designation])) for designation in sorted(totals)]


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 1:
        print("Usage: python prepare_reference.py INPUT.csv", file=sys.stderr)
        return 2
    try:
        rows = read_reference(argv[0])
    except (ValidationError, OSError, UnicodeError, csv.Error) as exc:
        print(f"prepare_reference.py: {exc}", file=sys.stderr)
        return 1

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("designation", "quantity"))
    writer.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
