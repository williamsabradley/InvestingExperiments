# Data Inputs

Place real historical ASX data here when available.

Expected price files:

```text
data/prices/BHP.csv
data/prices/CBA.csv
data/prices/A200.csv
...
```

Minimum columns:

```text
date,adjusted_close,volume
```

Point-in-time ASX-listed instrument universe file:

```text
data/universes/asx_universe.csv
```

Expected columns:

```text
ticker,start_date,end_date
```

Optional metadata columns can be added, for example:

```text
instrument_type,name
```

The loader does not restrict the universe to ordinary shares. ETFs, LICs,
listed trusts, index products, and other ASX-listed investment vehicles can be
included when they have price data.

The default A200 benchmark ticker is `A200`. It can be included as a price
file without being included in the random portfolio universe; `config.yaml`
excludes it from random selection by default.

CPI file for proposed indexation CGT:

```text
data/cpi/australia_cpi_quarterly.csv
```

Expected columns:

```text
date,cpi
```

Historical tax rates file:

```text
data/tax_rates/australian_resident_tax_rates.csv
```

Expected columns:

```text
fy,lower,upper,rate
```
