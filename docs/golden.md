# Golden Test Case

Input: hours 0–7 at 50 req/s, 8–17 at 300, 18–23 at 100; 100 users; 50 GB storage; 100 GB out.

| Result | Expected |
|---|---|
| IaaS Small need | 1, then 5, then 2 |
| On-demand IaaS | ₹9,000 |
| Reserved IaaS | ₹9,240 |
| PaaS | ₹8,340 |
| SaaS | ₹15,000 |
| On-premise (2 servers) | ₹19,333.33 |
| Mixed (2 reserved Small) | ₹7,656 |
| IaaS waste / saved | 41.7% / ₹6,000 |
| IaaS breach hours | 8 |
| PaaS breach hours | 8, 9 |
| Break-even vs on-demand IaaS alone | month 161 |

The app's break-even uses the cheapest public cloud option (here PaaS at ₹8,340), so it gives a later month than the last row. Test both inputs to the function.
