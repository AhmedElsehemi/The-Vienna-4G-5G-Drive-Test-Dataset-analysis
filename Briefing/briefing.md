# Data briefing

- Rows analysed: 2,892,850
- Rows dropped for missing operator: 279
- Operators: A, B, C
- Weak coverage means best RSRP below -110 dBm
- Points are one per measurement ID and operator (strongest cell or beam)
- Scanner LTE reports CINR in the SINR column

| tech | source | operator | rows | points | site_match_% | median_rsrp | median_rsrq | median_sinr | weak_% | median_dl | median_ul |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LTE | phone | A | 299307 | 298888 | 53.7 | -89.1 | -12.5 | 10.2 | 0.5 | 22.4 | 0.4 |
| LTE | phone | B | 146518 | 146362 | 31.1 | -86.7 | -12.6 | 10.4 | 1.4 | 1.4 | 3.1 |
| LTE | phone | C | 150442 | 150220 | 50.4 | -89.1 | -12.4 | 10.0 | 1.3 | 1.9 | 0.5 |
| LTE | scanner | A | 328822 | 116254 | 48.7 | -83.1 | -12.0 | 5.7 | 5.4 | - | - |
| LTE | scanner | B | 71949 | 28753 | 25.6 | -86.1 | -12.8 | 3.2 | 5.7 | - | - |
| LTE | scanner | C | 128953 | 48450 | 34.5 | -81.5 | -12.7 | 4.2 | 1.6 | - | - |
| 5G | phone | A | 164141 | 55898 | 34.9 | -94.2 | -11.1 | 9.2 | 9.3 | 84.0 | 0.3 |
| 5G | scanner | A | 980066 | 108345 | 17.4 | -85.9 | -12.0 | 7.1 | 6.2 | - | - |
| 5G | scanner | B | 335543 | 16582 | 0.0 | -85.0 | -12.5 | 7.2 | 5.1 | - | - |
| 5G | scanner | C | 287109 | 16946 | 0.0 | -94.8 | -12.0 | 8.6 | 10.5 | - | - |