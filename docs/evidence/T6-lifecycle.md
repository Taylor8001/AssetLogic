# T6 · Equipment lifecycle dates

Automated run on Taylor's build, December 13, 2026. The [calculation tests](../../tests/test_lifecycle.py) and [Streamlit register test](../../tests/test_equipment.py) used **2027-02-28** as the fixed evaluation date. The register used a temporary SQLite database.

## Coverage boundaries

Each end date was tested against every end date for the other flag. All 25 combinations matched the expected independent results.

| End date | Relative day | Expected | Observed warranty | Observed support |
| --- | --- | --- | --- | --- |
| 2027-02-27 | −1 | Expired | Expired | Expired |
| 2027-02-28 | 0 | Due soon | Due soon | Due soon |
| 2027-04-29 | 60 | Due soon | Due soon | Due soon |
| 2027-04-30 | 61 | Current | Current | Current |
| Missing | — | Unknown | Unknown | Unknown |

## Leap-day purchase and deferral

The test used LAP-001 with a 2024-02-29 purchase, three-year Laptop policy, 2027-02-27 warranty end and 2027-04-30 support end. The existing IT review assigned Medium.

| Action | Expected | Observed |
| --- | --- | --- |
| Advance from February 27 to 28, 2027 | Age advances from 2 to 3. Warranty expires independently. | Age 3, warranty Expired, support Current, IT priority Medium. The device revision did not change. |
| Leave IT's planned date blank | Use the policy anniversary as a labeled fallback | Forecast 2027-02-28, labeled Policy fallback |
| Save IT's deferral to 2028-06-01 and reopen | Preserve the policy date and use IT's choice | Policy 2027-02-28, IT and forecast 2028-06-01, labeled IT plan. Reviews and the saved 2027 plan were unchanged. |
| Evaluate age in the next leap year | Age advances on February 29 | Age 3 on 2028-02-28 and 4 on 2028-02-29 |

## Reproduce

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v -k t6
```

```text
Ran 3 tests in 1.308s

OK
```
