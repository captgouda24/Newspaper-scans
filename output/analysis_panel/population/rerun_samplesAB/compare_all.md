
### all population terms

| table | spec | term | note | old | A new default | B labelled only |
|---|---|---|---|---|---|---|
| 1 cross 5 states | `gap ~ lcpop + ldhchi | py + pm + sy` | lcpop |  | 0.008 (0.017) N=33,554 p=168 c=111 | 0.003 (0.016) N=39,766 p=168 c=111 | 0.008 (0.017) N=33,655 p=168 c=111 |
| 1 cross 5 states | `lp ~ lcpop + ldhchi + ldhmin + rail | pym + sy` | lcpop |  | -0.000 (0.019) N=42,913 p=168 c=111 | -0.005 (0.018) N=53,326 p=168 c=111 | -0.002 (0.019) N=43,130 p=168 c=111 |
| 1 cross 5 states | `lp ~ lcpop + ldhchi | pym + psy` | lcpop | product x state x year FE | 0.009 (0.017) N=42,794 p=168 c=111 | 0.006 (0.015) N=53,269 p=168 c=111 | 0.008 (0.017) N=43,008 p=168 c=111 |
| 1 cross 5 states | `lp ~ lcpop + ldhchi | pym + sy` | lcpop |  | 0.004 (0.019) N=42,913 p=168 c=111 | -0.004 (0.019) N=53,326 p=168 c=111 | 0.002 (0.020) N=43,130 p=168 c=111 |
| 1 cross 5 states | `lp ~ lcpop + lmi_chi + lmi_mkt | pym + sy` | lcpop |  | 0.001 (0.019) N=42,913 p=168 c=111 | -0.006 (0.019) N=53,326 p=168 c=111 | -0.001 (0.020) N=43,130 p=168 c=111 |
| 1 cross 5 states | `lp ~ lcpop | pym + sy` | lcpop |  | -0.003 (0.019) N=42,913 p=168 c=111 | -0.008 (0.018) N=53,326 p=168 c=111 | -0.005 (0.019) N=43,130 p=168 c=111 |
| 1 cross all | `gap ~ lcpop + ldhchi | py + pm + sy` | lcpop |  | 0.007 (0.017) N=35,970 p=299 c=202 | 0.001 (0.016) N=43,281 p=302 c=204 | 0.006 (0.016) N=36,657 p=300 c=203 |
| 1 cross all | `lp ~ lcpop + ldhchi + ldhmin + rail | pym + sy` | lcpop |  | -0.002 (0.019) N=46,519 p=305 c=207 | -0.009 (0.018) N=58,455 p=309 c=210 | -0.004 (0.019) N=47,501 p=306 c=208 |
| 1 cross all | `lp ~ lcpop + ldhchi | pym + psy` | lcpop | product x state x year FE | 0.009 (0.017) N=46,234 p=279 c=190 | 0.006 (0.015) N=58,147 p=281 c=192 | 0.007 (0.017) N=47,199 p=280 c=191 |
| 1 cross all | `lp ~ lcpop + ldhchi | pym + sy` | lcpop |  | 0.003 (0.019) N=46,519 p=305 c=207 | -0.007 (0.018) N=58,455 p=309 c=210 | 0.000 (0.019) N=47,501 p=306 c=208 |
| 1 cross all | `lp ~ lcpop + lmi_chi + lmi_mkt | pym + sy` | lcpop |  | -0.001 (0.019) N=46,519 p=305 c=207 | -0.009 (0.018) N=58,455 p=309 c=210 | -0.004 (0.019) N=47,501 p=306 c=208 |
| 1 cross all | `lp ~ lcpop | pym + sy` | lcpop |  | -0.004 (0.019) N=46,519 p=305 c=207 | -0.010 (0.017) N=58,455 p=309 c=210 | -0.006 (0.019) N=47,501 p=306 c=208 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | butter | 0.109 (0.039) N=2,425 p=96 c=78 | 0.030 (0.029) N=6,402 p=184 c=136 | 0.111 (0.039) N=2,441 p=98 c=80 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | cattle | -0.024 (0.033) N=3,771 p=121 c=94 | -0.024 (0.033) N=3,792 p=122 c=95 | -0.024 (0.033) N=3,792 p=122 c=95 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | corn | 0.007 (0.033) N=8,921 p=238 c=163 | 0.006 (0.032) N=9,185 p=239 c=164 | 0.006 (0.032) N=9,185 p=239 c=164 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | eggs | 0.049 (0.023) N=2,600 p=102 c=83 | 0.038 (0.013) N=6,632 p=194 c=143 | 0.050 (0.022) N=2,616 p=103 c=84 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | hay | 0.070 (0.041) N=3,785 p=131 c=100 | 0.072 (0.041) N=3,901 p=132 c=101 | 0.072 (0.041) N=3,901 p=132 c=101 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | hogs_live | -0.000 (0.021) N=5,573 p=149 c=114 | 0.001 (0.021) N=5,602 p=150 c=114 | 0.001 (0.021) N=5,602 p=150 c=114 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | oats | -0.033 (0.020) N=8,793 p=224 c=153 | -0.039 (0.020) N=9,074 p=225 c=154 | -0.039 (0.020) N=9,074 p=225 c=154 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | potatoes | -0.028 (0.029) N=1,610 p=65 c=51 | -0.027 (0.024) N=4,592 p=157 c=117 | -0.027 (0.029) N=1,621 p=65 c=51 |
| 1 cross by product | `lp ~ lcpop + ldhchi | ym + sy` | lcpop | wheat | 0.019 (0.010) N=8,756 p=223 c=150 | 0.019 (0.010) N=8,967 p=224 c=151 | 0.019 (0.010) N=8,967 p=224 c=151 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | butter | 0.122 (0.044) N=2,425 p=96 c=78 | 0.041 (0.030) N=6,402 p=184 c=136 | 0.124 (0.044) N=2,441 p=98 c=80 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | cattle | -0.009 (0.036) N=3,771 p=121 c=94 | -0.010 (0.036) N=3,792 p=122 c=95 | -0.010 (0.036) N=3,792 p=122 c=95 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | corn | -0.027 (0.033) N=8,921 p=238 c=163 | -0.029 (0.033) N=9,185 p=239 c=164 | -0.029 (0.033) N=9,185 p=239 c=164 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | eggs | 0.056 (0.021) N=2,600 p=102 c=83 | 0.038 (0.013) N=6,632 p=194 c=143 | 0.057 (0.021) N=2,616 p=103 c=84 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | hay | 0.024 (0.042) N=3,785 p=131 c=100 | 0.025 (0.041) N=3,901 p=132 c=101 | 0.025 (0.041) N=3,901 p=132 c=101 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | hogs_live | 0.031 (0.012) N=5,573 p=149 c=114 | 0.031 (0.013) N=5,602 p=150 c=114 | 0.031 (0.013) N=5,602 p=150 c=114 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | oats | -0.054 (0.021) N=8,793 p=224 c=153 | -0.059 (0.021) N=9,074 p=225 c=154 | -0.059 (0.021) N=9,074 p=225 c=154 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | potatoes | -0.020 (0.030) N=1,610 p=65 c=51 | -0.014 (0.024) N=4,592 p=157 c=117 | -0.020 (0.030) N=1,621 p=65 c=51 |
| 1 cross by product | `lp ~ lcpop | ym + sy` | lcpop | wheat | 0.024 (0.008) N=8,756 p=223 c=150 | 0.023 (0.008) N=8,967 p=224 c=151 | 0.023 (0.008) N=8,967 p=224 c=151 |
| 1 cross east OH IA MI | `gap ~ lcpop + ldhchi | py + pm + sy` | lcpop |  | 0.017 (0.024) N=23,382 p=101 c=68 | 0.008 (0.023) N=27,403 p=101 c=68 | 0.017 (0.024) N=23,463 p=101 c=68 |
| 1 cross east OH IA MI | `lp ~ lcpop + ldhchi + ldhmin + rail | pym + sy` | lcpop |  | -0.001 (0.026) N=31,015 p=101 c=68 | -0.006 (0.024) N=38,266 p=101 c=68 | -0.003 (0.026) N=31,212 p=101 c=68 |
| 1 cross east OH IA MI | `lp ~ lcpop + ldhchi | pym + psy` | lcpop | product x state x year FE | 0.009 (0.024) N=30,953 p=101 c=68 | 0.004 (0.020) N=38,236 p=101 c=68 | 0.007 (0.024) N=31,147 p=101 c=68 |
| 1 cross east OH IA MI | `lp ~ lcpop + ldhchi | pym + sy` | lcpop |  | 0.002 (0.027) N=31,015 p=101 c=68 | -0.006 (0.025) N=38,266 p=101 c=68 | -0.000 (0.027) N=31,212 p=101 c=68 |
| 1 cross east OH IA MI | `lp ~ lcpop + lmi_chi + lmi_mkt | pym + sy` | lcpop |  | -0.002 (0.026) N=31,015 p=101 c=68 | -0.008 (0.025) N=38,266 p=101 c=68 | -0.004 (0.027) N=31,212 p=101 c=68 |
| 1 cross east OH IA MI | `lp ~ lcpop | pym + sy` | lcpop |  | -0.003 (0.027) N=31,015 p=101 c=68 | -0.008 (0.025) N=38,266 p=101 c=68 | -0.005 (0.027) N=31,212 p=101 c=68 |
| 1 cross plains KS NE | `gap ~ lcpop + ldhchi | py + pm + sy` | lcpop |  | 0.012 (0.018) N=10,162 p=67 c=43 | 0.010 (0.016) N=12,359 p=67 c=43 | 0.012 (0.018) N=10,182 p=67 c=43 |
| 1 cross plains KS NE | `lp ~ lcpop + ldhchi + ldhmin + rail | pym + sy` | lcpop |  | 0.010 (0.022) N=10,679 p=67 c=43 | 0.011 (0.018) N=13,779 p=67 c=43 | 0.010 (0.022) N=10,699 p=67 c=43 |
| 1 cross plains KS NE | `lp ~ lcpop + ldhchi | pym + psy` | lcpop | product x state x year FE | 0.022 (0.022) N=10,645 p=67 c=43 | 0.025 (0.020) N=13,726 p=67 c=43 | 0.022 (0.022) N=10,665 p=67 c=43 |
| 1 cross plains KS NE | `lp ~ lcpop + ldhchi | pym + sy` | lcpop |  | 0.018 (0.020) N=10,679 p=67 c=43 | 0.017 (0.018) N=13,779 p=67 c=43 | 0.018 (0.020) N=10,699 p=67 c=43 |
| 1 cross plains KS NE | `lp ~ lcpop + lmi_chi + lmi_mkt | pym + sy` | lcpop |  | 0.015 (0.019) N=10,679 p=67 c=43 | 0.023 (0.016) N=13,779 p=67 c=43 | 0.015 (0.019) N=10,699 p=67 c=43 |
| 1 cross plains KS NE | `lp ~ lcpop | pym + sy` | lcpop |  | -0.003 (0.027) N=10,679 p=67 c=43 | 0.002 (0.024) N=13,779 p=67 c=43 | -0.003 (0.027) N=10,699 p=67 c=43 |
| 1 cross town pop | `lp ~ lcpop + ldhchi | pym + sy` | lcpop | same sample, county pop only | 0.052 (0.023) N=26,298 p=148 c=95 | 0.029 (0.025) N=32,936 p=148 c=95 | 0.055 (0.022) N=26,373 p=148 c=95 |
| 1 cross town pop | `lp ~ ltpop + lcpop + ldhchi | pym + sy` | lcpop |  | 0.039 (0.060) N=26,298 p=148 c=95 | 0.045 (0.055) N=32,936 p=148 c=95 | 0.042 (0.060) N=26,373 p=148 c=95 |
| 1 cross town pop | `lp ~ ltpop + lcpop + ldhchi | pym + sy` | ltpop |  | 0.008 (0.027) N=26,298 p=148 c=95 | -0.009 (0.023) N=32,936 p=148 c=95 | 0.007 (0.027) N=26,373 p=148 c=95 |
| 1 cross town pop | `lp ~ ltpop | pym + sy` | ltpop |  | 0.022 (0.010) N=26,298 p=148 c=95 | 0.009 (0.010) N=32,936 p=148 c=95 | 0.023 (0.009) N=26,373 p=148 c=95 |
| 2 within 5 states | `lp ~ lcpop + ldhchi + rail | pym + sy + cty` | lcpop |  | -0.009 (0.039) N=42,913 p=168 c=111 | -0.007 (0.036) N=53,326 p=168 c=111 | -0.009 (0.039) N=43,130 p=168 c=111 |
| 2 within 5 states | `lp ~ lcpop | pym + cty` | lcpop |  | 0.086 (0.023) N=42,913 p=168 c=111 | 0.078 (0.020) N=53,326 p=168 c=111 | 0.087 (0.023) N=43,130 p=168 c=111 |
| 2 within 5 states | `lp ~ lcpop | pym + lccn` | lcpop |  | 0.075 (0.035) N=42,911 p=166 c=111 | 0.082 (0.030) N=53,324 p=166 c=111 | 0.076 (0.035) N=43,128 p=166 c=111 |
| 2 within 5 states | `lp ~ lcpop | pym + psy + cty` | lcpop | product x state x year FE | -0.043 (0.030) N=42,794 p=168 c=111 | -0.041 (0.027) N=53,269 p=168 c=111 | -0.042 (0.030) N=43,008 p=168 c=111 |
| 2 within 5 states | `lp ~ lcpop | pym + sy + cty` | lcpop |  | -0.012 (0.027) N=42,913 p=168 c=111 | -0.012 (0.025) N=53,326 p=168 c=111 | -0.012 (0.027) N=43,130 p=168 c=111 |
| 2 within 5 states | `lp ~ lcpop_census | pym + cty` | lcpop_census | census years +-1 only | 0.071 (0.070) N=9,562 p=121 c=93 | 0.026 (0.062) N=11,719 p=122 c=94 | 0.071 (0.070) N=9,580 p=122 c=94 |
| 2 within 5 states | `lp ~ lcpop_census | pym + sy + cty` | lcpop_census | census years +-1 only | -0.045 (0.053) N=9,562 p=121 c=93 | -0.049 (0.053) N=11,719 p=122 c=94 | -0.046 (0.053) N=9,580 p=122 c=94 |
| 2 within all | `lp ~ lcpop + ldhchi + rail | pym + sy + cty` | lcpop |  | -0.010 (0.038) N=46,518 p=304 c=206 | -0.017 (0.035) N=58,454 p=308 c=209 | -0.015 (0.038) N=47,500 p=305 c=207 |
| 2 within all | `lp ~ lcpop | pym + cty` | lcpop |  | 0.076 (0.022) N=46,524 p=307 c=207 | 0.068 (0.020) N=58,459 p=311 c=210 | 0.072 (0.023) N=47,506 p=308 c=208 |
| 2 within all | `lp ~ lcpop | pym + lccn` | lcpop |  | 0.070 (0.032) N=46,520 p=303 c=207 | 0.075 (0.028) N=58,455 p=307 c=210 | 0.062 (0.032) N=47,502 p=304 c=208 |
| 2 within all | `lp ~ lcpop | pym + psy + cty` | lcpop | product x state x year FE | -0.043 (0.030) N=46,233 p=278 c=189 | -0.041 (0.027) N=58,146 p=280 c=191 | -0.043 (0.030) N=47,198 p=279 c=190 |
| 2 within all | `lp ~ lcpop | pym + sy + cty` | lcpop |  | -0.014 (0.027) N=46,518 p=304 c=206 | -0.015 (0.025) N=58,454 p=308 c=209 | -0.015 (0.028) N=47,500 p=305 c=207 |
| 2 within all | `lp ~ lcpop_census | pym + cty` | lcpop_census | census years +-1 only | 0.066 (0.067) N=10,265 p=156 c=126 | 0.017 (0.061) N=12,717 p=160 c=130 | 0.049 (0.072) N=10,448 p=159 c=129 |
| 2 within all | `lp ~ lcpop_census | pym + sy + cty` | lcpop_census | census years +-1 only | -0.050 (0.052) N=10,264 p=156 c=126 | -0.049 (0.054) N=12,716 p=160 c=130 | -0.052 (0.053) N=10,447 p=159 c=129 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | butter | 0.207 (0.235) N=2,431 p=87 c=65 | 0.064 (0.096) N=6,429 p=191 c=134 | 0.212 (0.233) N=2,451 p=90 c=68 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | cattle | 0.156 (0.089) N=3,775 p=112 c=83 | 0.157 (0.089) N=3,796 p=113 c=84 | 0.157 (0.089) N=3,796 p=113 c=84 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | corn | 0.061 (0.052) N=8,934 p=241 c=156 | 0.075 (0.051) N=9,202 p=242 c=157 | 0.075 (0.051) N=9,202 p=242 c=157 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | eggs | -0.045 (0.040) N=2,628 p=96 c=74 | -0.124 (0.046) N=6,653 p=194 c=137 | -0.036 (0.044) N=2,650 p=100 c=78 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | hay | 0.157 (0.046) N=3,806 p=133 c=95 | 0.153 (0.047) N=3,922 p=134 c=96 | 0.153 (0.047) N=3,922 p=134 c=96 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | hogs_live | 0.148 (0.030) N=5,571 p=138 c=100 | 0.144 (0.029) N=5,602 p=140 c=102 | 0.144 (0.029) N=5,602 p=140 c=102 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | oats | -0.053 (0.031) N=8,802 p=224 c=144 | -0.053 (0.030) N=9,085 p=225 c=145 | -0.053 (0.030) N=9,085 p=225 c=145 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | potatoes | -0.036 (0.297) N=1,628 p=67 c=49 | 0.211 (0.110) N=4,618 p=156 c=112 | -0.034 (0.296) N=1,642 p=70 c=52 |
| 2 within by product | `lp ~ lcpop | ym + cty` | lcpop | wheat | 0.043 (0.027) N=8,773 p=228 c=146 | 0.046 (0.027) N=8,988 p=229 c=147 | 0.046 (0.027) N=8,988 p=229 c=147 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | butter | 0.614 (0.087) N=2,409 p=80 c=62 | 0.146 (0.121) N=6,395 p=177 c=129 | 0.614 (0.087) N=2,426 p=83 c=65 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | cattle | -0.049 (0.068) N=3,759 p=109 c=82 | -0.048 (0.068) N=3,780 p=110 c=83 | -0.048 (0.068) N=3,780 p=110 c=83 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | corn | -0.035 (0.085) N=8,911 p=228 c=153 | -0.037 (0.085) N=9,175 p=229 c=154 | -0.037 (0.085) N=9,175 p=229 c=154 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | eggs | -0.115 (0.063) N=2,583 p=87 c=69 | -0.045 (0.050) N=6,623 p=185 c=134 | -0.119 (0.064) N=2,602 p=91 c=73 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | hay | -0.128 (0.060) N=3,778 p=125 c=94 | -0.126 (0.060) N=3,894 p=126 c=95 | -0.126 (0.060) N=3,894 p=126 c=95 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | hogs_live | 0.017 (0.076) N=5,557 p=133 c=98 | 0.018 (0.076) N=5,588 p=136 c=100 | 0.018 (0.076) N=5,588 p=136 c=100 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | oats | -0.165 (0.023) N=8,781 p=213 c=142 | -0.165 (0.023) N=9,062 p=214 c=143 | -0.165 (0.023) N=9,062 p=214 c=143 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | potatoes | -0.440 (0.563) N=1,606 p=61 c=47 | -0.091 (0.074) N=4,583 p=148 c=108 | -0.435 (0.563) N=1,620 p=64 c=50 |
| 2 within by product | `lp ~ lcpop | ym + sy + cty` | lcpop | wheat | -0.045 (0.019) N=8,749 p=217 c=144 | -0.045 (0.019) N=8,960 p=218 c=145 | -0.045 (0.019) N=8,960 p=218 c=145 |
| 2 within east OH IA MI | `lp ~ lcpop + ldhchi + rail | pym + sy + cty` | lcpop |  | 0.054 (0.064) N=31,015 p=101 c=68 | 0.042 (0.058) N=38,266 p=101 c=68 | 0.055 (0.063) N=31,212 p=101 c=68 |
| 2 within east OH IA MI | `lp ~ lcpop | pym + cty` | lcpop |  | 0.111 (0.050) N=31,015 p=101 c=68 | 0.090 (0.043) N=38,266 p=101 c=68 | 0.112 (0.050) N=31,212 p=101 c=68 |
| 2 within east OH IA MI | `lp ~ lcpop | pym + lccn` | lcpop |  | 0.120 (0.055) N=31,015 p=101 c=68 | 0.112 (0.045) N=38,266 p=101 c=68 | 0.120 (0.054) N=31,212 p=101 c=68 |
| 2 within east OH IA MI | `lp ~ lcpop | pym + psy + cty` | lcpop | product x state x year FE | 0.048 (0.036) N=30,953 p=101 c=68 | 0.036 (0.033) N=38,236 p=101 c=68 | 0.048 (0.036) N=31,147 p=101 c=68 |
| 2 within east OH IA MI | `lp ~ lcpop | pym + sy + cty` | lcpop |  | 0.050 (0.032) N=31,015 p=101 c=68 | 0.038 (0.031) N=38,266 p=101 c=68 | 0.051 (0.032) N=31,212 p=101 c=68 |
| 2 within east OH IA MI | `lp ~ lcpop_census | pym + cty` | lcpop_census | census years +-1 only | 0.146 (0.094) N=6,795 p=76 c=58 | 0.126 (0.087) N=8,187 p=77 c=59 | 0.145 (0.094) N=6,813 p=77 c=59 |
| 2 within east OH IA MI | `lp ~ lcpop_census | pym + sy + cty` | lcpop_census | census years +-1 only | 0.053 (0.035) N=6,795 p=76 c=58 | 0.048 (0.039) N=8,187 p=77 c=59 | 0.052 (0.035) N=6,813 p=77 c=59 |
| 2 within plains KS NE | `lp ~ lcpop + ldhchi + rail | pym + sy + cty` | lcpop |  | -0.094 (0.039) N=10,679 p=67 c=43 | -0.088 (0.045) N=13,779 p=67 c=43 | -0.094 (0.039) N=10,699 p=67 c=43 |
| 2 within plains KS NE | `lp ~ lcpop | pym + cty` | lcpop |  | -0.083 (0.039) N=10,681 p=67 c=43 | -0.060 (0.035) N=13,781 p=67 c=43 | -0.083 (0.039) N=10,701 p=67 c=43 |
| 2 within plains KS NE | `lp ~ lcpop | pym + lccn` | lcpop |  | -0.086 (0.035) N=10,679 p=65 c=43 | -0.044 (0.035) N=13,779 p=65 c=43 | -0.086 (0.035) N=10,699 p=65 c=43 |
| 2 within plains KS NE | `lp ~ lcpop | pym + psy + cty` | lcpop | product x state x year FE | -0.085 (0.036) N=10,645 p=67 c=43 | -0.081 (0.039) N=13,726 p=67 c=43 | -0.085 (0.036) N=10,665 p=67 c=43 |
| 2 within plains KS NE | `lp ~ lcpop | pym + sy + cty` | lcpop |  | -0.082 (0.032) N=10,679 p=67 c=43 | -0.063 (0.033) N=13,779 p=67 c=43 | -0.082 (0.032) N=10,699 p=67 c=43 |
| 2 within plains KS NE | `lp ~ lcpop_census | pym + cty` | lcpop_census | census years +-1 only | -0.214 (0.074) N=2,540 p=45 c=35 | -0.151 (0.076) N=3,269 p=45 c=35 | -0.214 (0.074) N=2,540 p=45 c=35 |
| 2 within plains KS NE | `lp ~ lcpop_census | pym + sy + cty` | lcpop_census | census years +-1 only | -0.212 (0.057) N=2,538 p=45 c=35 | -0.155 (0.076) N=3,267 p=45 c=35 | -0.212 (0.057) N=2,538 p=45 c=35 |
| 2 within plains checks | `gap ~ lcpop | py + pm + psy + cty` | lcpop | gap to Chicago/NY | -0.081 (0.030) N=10,149 p=67 c=43 | -0.067 (0.032) N=12,353 p=67 c=43 | -0.081 (0.030) N=10,169 p=67 c=43 |
| 2 within plains checks | `lp ~ lcpop | pym + psy + cty` | lcpop | 1880-1922 only | -0.113 (0.047) N=9,429 p=66 c=43 | -0.106 (0.058) N=12,432 p=66 c=43 | -0.113 (0.047) N=9,449 p=66 c=43 |
| 2 within plains checks | `lp ~ lcpop | pym + psy + cty` | lcpop | butter eggs potatoes | -0.439 (0.547) N=325 p=13 c=13 | -0.176 (0.169) N=3,388 p=47 c=36 | -0.439 (0.547) N=325 p=13 c=13 |
| 2 within plains checks | `lp ~ lcpop | pym + psy + cty` | lcpop | wheat corn hogs | -0.066 (0.042) N=6,512 p=65 c=42 | -0.066 (0.042) N=6,525 p=65 c=42 | -0.066 (0.042) N=6,525 p=65 c=42 |
| 2 within town pop | `lp ~ ltpop + lcpop | pym + sy + cty` | lcpop |  | 0.107 (0.101) N=26,297 p=147 c=94 | 0.178 (0.111) N=32,935 p=147 c=94 | 0.109 (0.103) N=26,372 p=147 c=94 |
| 2 within town pop | `lp ~ ltpop + lcpop | pym + sy + cty` | ltpop |  | -0.057 (0.044) N=26,297 p=147 c=94 | -0.096 (0.051) N=32,935 p=147 c=94 | -0.056 (0.045) N=26,372 p=147 c=94 |
| 2 within town pop | `lp ~ ltpop | pym + cty` | ltpop |  | 0.039 (0.046) N=26,300 p=148 c=94 | 0.028 (0.044) N=32,937 p=148 c=94 | 0.040 (0.046) N=26,375 p=148 c=94 |
| 3 netgap | `netgap ~ lcpop | pym + cty` | lcpop | within county | 0.005 (0.036) N=32,974 p=294 c=196 | 0.011 (0.037) N=35,482 p=295 c=197 | -0.000 (0.036) N=33,658 p=295 c=197 |
| 3 netgap | `netgap ~ lcpop | pym + sy` | lcpop |  | -0.074 (0.035) N=32,970 p=295 c=199 | -0.078 (0.033) N=35,477 p=296 c=200 | -0.075 (0.034) N=33,653 p=296 c=200 |
| 3 netgap | `netgap ~ lcpop | pym + sy + cty` | lcpop | within county | -0.100 (0.037) N=32,966 p=291 c=195 | -0.104 (0.037) N=35,473 p=292 c=196 | -0.100 (0.037) N=33,649 p=292 c=196 |
| 3 netgap 5 states | `netgap ~ lcpop | pym + sy` | lcpop |  | -0.073 (0.036) N=30,682 p=168 c=111 | -0.076 (0.034) N=32,484 p=168 c=111 | -0.072 (0.035) N=30,784 p=168 c=111 |
| 3 netgap 5 states | `netgap ~ lcpop | pym + sy + cty` | lcpop | within county | -0.098 (0.038) N=30,681 p=167 c=110 | -0.102 (0.038) N=32,483 p=167 c=110 | -0.097 (0.037) N=30,783 p=167 c=110 |
| 3 spread | `spread ~ lcpop + ldhchi | py + pm + state` | lcpop |  | -0.003 (0.013) N=3,028 p=50 c=38 | 0.000 (0.014) N=3,040 p=51 c=39 | 0.000 (0.014) N=3,040 p=51 c=39 |
| 3 spread | `spread ~ lcpop + ldhchi | py + sy` | lcpop |  | -0.015 (0.010) N=3,023 p=48 c=38 | -0.014 (0.011) N=3,035 p=49 c=39 | -0.014 (0.011) N=3,035 p=49 c=39 |
| 3 spread | `spread ~ lcpop | py + cty` | lcpop | within county | 0.048 (0.072) N=3,026 p=48 c=36 | 0.052 (0.073) N=3,039 p=50 c=38 | 0.052 (0.073) N=3,039 p=50 c=38 |
| 3 spread | `spread ~ lcpop | py + pm` | lcpop |  | -0.038 (0.024) N=3,029 p=51 c=39 | -0.035 (0.024) N=3,041 p=52 c=40 | -0.035 (0.024) N=3,041 p=52 c=40 |
| 3 spread | `spread ~ lcpop | py + sy + cty` | lcpop | within county | -0.141 (0.100) N=3,021 p=46 c=36 | -0.142 (0.099) N=3,034 p=48 c=38 | -0.142 (0.099) N=3,034 p=48 c=38 |
| 3 spread 5 states | `spread ~ lcpop + ldhchi | py + sy` | lcpop |  | -0.021 (0.010) N=2,658 p=43 c=34 | -0.020 (0.010) N=2,670 p=44 c=35 | -0.020 (0.010) N=2,670 p=44 c=35 |
| 3 spread 5 states | `spread ~ lcpop | py + cty` | lcpop | within county | 0.058 (0.075) N=2,660 p=43 c=32 | 0.061 (0.075) N=2,673 p=45 c=34 | 0.061 (0.075) N=2,673 p=45 c=34 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | butter | -0.010 (0.029) N=809 p=29 c=22 | -0.010 (0.029) N=810 p=30 c=23 | -0.010 (0.029) N=810 p=30 c=23 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | corn | 0.071 (0.060) N=457 p=28 c=20 | 0.085 (0.056) N=461 p=28 c=20 | 0.085 (0.056) N=461 p=28 c=20 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | eggs | -0.022 (0.012) N=695 p=31 c=23 | -0.016 (0.014) N=696 p=31 c=23 | -0.016 (0.014) N=696 p=31 c=23 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | hay | 0.320 (0.154) N=246 p=7 c=6 | 0.320 (0.154) N=246 p=7 c=6 | 0.320 (0.154) N=246 p=7 c=6 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | oats | -0.084 (0.041) N=322 p=18 c=14 | -0.083 (0.040) N=327 p=19 c=15 | -0.083 (0.040) N=327 p=19 c=15 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | potatoes | -0.005 (0.025) N=346 p=20 c=15 | -0.017 (0.029) N=347 p=21 c=16 | -0.017 (0.029) N=347 p=21 c=16 |
| 3 spread by product | `spread ~ lcpop + ldhchi | year + pm + state` | lcpop | wheat | 0.202 (0.042) N=149 p=8 c=8 | 0.202 (0.042) N=149 p=8 c=8 | 0.202 (0.042) N=149 p=8 c=8 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | butter within county | 0.408 (0.237) N=809 p=29 c=22 | 0.408 (0.237) N=809 p=29 c=22 | 0.408 (0.237) N=809 p=29 c=22 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | corn within county | -0.487 (0.441) N=453 p=24 c=16 | -0.503 (0.440) N=457 p=24 c=16 | -0.503 (0.440) N=457 p=24 c=16 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | eggs within county | -0.107 (0.134) N=694 p=30 c=22 | -0.076 (0.130) N=696 p=31 c=23 | -0.076 (0.130) N=696 p=31 c=23 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | hay within county | -0.475 (0.408) N=246 p=7 c=6 | -0.475 (0.408) N=246 p=7 c=6 | -0.475 (0.408) N=246 p=7 c=6 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | oats within county | -0.120 (0.101) N=319 p=15 c=11 | -0.121 (0.101) N=322 p=15 c=11 | -0.121 (0.101) N=322 p=15 c=11 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | potatoes within county | 0.217 (0.301) N=346 p=20 c=15 | 0.217 (0.301) N=346 p=20 c=15 | 0.217 (0.301) N=346 p=20 c=15 |
| 3 spread by product | `spread ~ lcpop | year + cty` | lcpop | wheat within county | -0.995 (1.169) N=148 p=7 c=7 | -0.995 (1.169) N=148 p=7 c=7 | -0.995 (1.169) N=148 p=7 c=7 |
| 3 spread town pop | `spread ~ ltpop + ldhchi | py + pm + state` | ltpop |  | 0.020 (0.026) N=2,361 p=36 c=27 | 0.019 (0.026) N=2,370 p=36 c=27 | 0.019 (0.026) N=2,370 p=36 c=27 |
| 3 spread town pop | `spread ~ ltpop | py + cty` | ltpop | within county | 0.056 (0.085) N=2,360 p=35 c=26 | 0.055 (0.085) N=2,370 p=36 c=27 | 0.055 (0.085) N=2,370 p=36 c=27 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop | product x state x year FE | 0.007 (0.018) N=27,530 p=166 c=110 | 0.008 (0.017) N=37,923 p=166 c=110 | 0.008 (0.018) N=27,662 p=166 c=110 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop_x_local | product x state x year FE | 0.052 (0.022) N=27,530 p=166 c=110 | 0.016 (0.018) N=37,923 p=166 c=110 | 0.053 (0.022) N=27,662 p=166 c=110 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop |  | 0.011 (0.019) N=27,632 p=166 c=110 | 0.016 (0.020) N=37,962 p=167 c=110 | 0.011 (0.019) N=27,766 p=166 c=110 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop_x_local |  | 0.012 (0.023) N=27,632 p=166 c=110 | -0.018 (0.021) N=37,962 p=167 c=110 | 0.013 (0.023) N=27,766 p=166 c=110 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop | within county | 0.086 (0.038) N=27,630 p=164 c=108 | 0.089 (0.033) N=37,961 p=166 c=109 | 0.087 (0.038) N=27,764 p=164 c=108 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop_x_local | within county | -0.021 (0.020) N=27,630 p=164 c=108 | -0.072 (0.017) N=37,961 p=166 c=109 | -0.019 (0.020) N=27,764 p=164 c=108 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | within county, product x state x year FE | -0.026 (0.034) N=27,528 p=164 c=108 | -0.021 (0.030) N=37,921 p=164 c=108 | -0.026 (0.034) N=27,660 p=164 c=108 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | within county, product x state x year FE | 0.078 (0.029) N=27,528 p=164 c=108 | 0.031 (0.020) N=37,921 p=164 c=108 | 0.080 (0.029) N=27,660 p=164 c=108 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop | within county | -0.017 (0.040) N=27,630 p=164 c=108 | 0.011 (0.033) N=37,961 p=166 c=109 | -0.017 (0.040) N=27,764 p=164 c=108 |
| 4 export vs local 5 states | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop_x_local | within county | -0.008 (0.020) N=27,630 p=164 c=108 | -0.069 (0.017) N=37,961 p=166 c=109 | -0.007 (0.020) N=27,764 p=164 c=108 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop | product x state x year FE | 0.007 (0.017) N=29,885 p=274 c=187 | 0.007 (0.017) N=41,380 p=276 c=189 | 0.007 (0.017) N=30,432 p=275 c=188 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop_x_local | product x state x year FE | 0.056 (0.022) N=29,885 p=274 c=187 | 0.017 (0.018) N=41,380 p=276 c=189 | 0.058 (0.022) N=30,432 p=275 c=188 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop |  | 0.012 (0.019) N=30,071 p=292 c=197 | 0.013 (0.019) N=41,589 p=299 c=201 | 0.011 (0.018) N=30,632 p=293 c=198 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop_x_local |  | 0.010 (0.023) N=30,071 p=292 c=197 | -0.015 (0.022) N=41,589 p=299 c=201 | 0.012 (0.022) N=30,632 p=293 c=198 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop | within county | 0.077 (0.037) N=30,072 p=289 c=192 | 0.079 (0.030) N=41,589 p=297 c=198 | 0.076 (0.036) N=30,633 p=290 c=193 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop_x_local | within county | -0.031 (0.020) N=30,072 p=289 c=192 | -0.063 (0.019) N=41,589 p=297 c=198 | -0.028 (0.020) N=30,633 p=290 c=193 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | within county, product x state x year FE | -0.027 (0.034) N=29,878 p=268 c=181 | -0.022 (0.030) N=41,373 p=270 c=183 | -0.028 (0.034) N=30,425 p=269 c=182 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | within county, product x state x year FE | 0.082 (0.029) N=29,878 p=268 c=181 | 0.033 (0.020) N=41,373 p=270 c=183 | 0.084 (0.028) N=30,425 p=269 c=182 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop | within county | -0.016 (0.040) N=30,066 p=287 c=192 | 0.005 (0.033) N=41,586 p=296 c=198 | -0.017 (0.040) N=30,627 p=288 c=193 |
| 4 export vs local all | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop_x_local | within county | -0.019 (0.020) N=30,066 p=287 c=192 | -0.061 (0.018) N=41,586 p=296 c=198 | -0.017 (0.020) N=30,627 p=288 c=193 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop | product x state x year FE | 0.005 (0.027) N=20,027 p=100 c=67 | 0.006 (0.026) N=27,235 p=100 c=67 | 0.006 (0.027) N=20,146 p=100 c=67 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop_x_local | product x state x year FE | 0.057 (0.028) N=20,027 p=100 c=67 | 0.023 (0.028) N=27,235 p=100 c=67 | 0.058 (0.027) N=20,146 p=100 c=67 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop |  | 0.010 (0.030) N=20,076 p=100 c=67 | 0.021 (0.030) N=27,251 p=100 c=67 | 0.011 (0.029) N=20,197 p=100 c=67 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop_x_local |  | 0.045 (0.029) N=20,076 p=100 c=67 | -0.018 (0.028) N=27,251 p=100 c=67 | 0.047 (0.028) N=20,197 p=100 c=67 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop | within county | 0.124 (0.071) N=20,075 p=99 c=66 | 0.122 (0.050) N=27,250 p=99 c=66 | 0.125 (0.071) N=20,196 p=99 c=66 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop_x_local | within county | 0.023 (0.032) N=20,075 p=99 c=66 | -0.041 (0.021) N=27,250 p=99 c=66 | 0.027 (0.033) N=20,196 p=99 c=66 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | within county, product x state x year FE | 0.061 (0.059) N=20,026 p=99 c=66 | 0.061 (0.038) N=27,234 p=99 c=66 | 0.059 (0.059) N=20,145 p=99 c=66 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | within county, product x state x year FE | 0.065 (0.033) N=20,026 p=99 c=66 | 0.025 (0.030) N=27,234 p=99 c=66 | 0.068 (0.033) N=20,145 p=99 c=66 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop | within county | 0.083 (0.058) N=20,075 p=99 c=66 | 0.096 (0.037) N=27,250 p=99 c=66 | 0.082 (0.057) N=20,196 p=99 c=66 |
| 4 export vs local east OH IA MI | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop_x_local | within county | 0.034 (0.031) N=20,075 p=99 c=66 | -0.043 (0.021) N=27,250 p=99 c=66 | 0.037 (0.031) N=20,196 p=99 c=66 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop | product x state x year FE | 0.020 (0.020) N=6,843 p=66 c=43 | 0.020 (0.020) N=9,917 p=66 c=43 | 0.020 (0.020) N=6,856 p=66 c=43 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy` | lcpop_x_local | product x state x year FE | 0.061 (0.053) N=6,843 p=66 c=43 | 0.022 (0.028) N=9,917 p=66 c=43 | 0.061 (0.053) N=6,856 p=66 c=43 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop |  | 0.016 (0.019) N=6,864 p=66 c=43 | 0.014 (0.019) N=9,957 p=66 c=43 | 0.016 (0.019) N=6,877 p=66 c=43 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy` | lcpop_x_local |  | -0.029 (0.048) N=6,864 p=66 c=43 | 0.012 (0.023) N=9,957 p=66 c=43 | -0.029 (0.048) N=6,877 p=66 c=43 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop | within county | -0.077 (0.051) N=6,865 p=65 c=42 | -0.054 (0.046) N=9,958 p=65 c=42 | -0.078 (0.051) N=6,878 p=65 c=42 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + cty` | lcpop_x_local | within county | 0.037 (0.021) N=6,865 p=65 c=42 | 0.043 (0.025) N=9,958 p=65 c=42 | 0.037 (0.021) N=6,878 p=65 c=42 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | within county, product x state x year FE | -0.065 (0.042) N=6,842 p=65 c=42 | -0.071 (0.050) N=9,916 p=65 c=42 | -0.066 (0.042) N=6,855 p=65 c=42 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | within county, product x state x year FE | 0.049 (0.022) N=6,842 p=65 c=42 | 0.033 (0.022) N=9,916 p=65 c=42 | 0.050 (0.022) N=6,855 p=65 c=42 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop | within county | -0.076 (0.042) N=6,863 p=65 c=42 | -0.060 (0.046) N=9,956 p=65 c=42 | -0.076 (0.042) N=6,876 p=65 c=42 |
| 4 export vs local plains KS NE | `lp ~ lcpop + lcpop_x_local | pym + sy + cty` | lcpop_x_local | within county | 0.037 (0.020) N=6,863 p=65 c=42 | 0.043 (0.025) N=9,956 p=65 c=42 | 0.037 (0.020) N=6,876 p=65 c=42 |
| 4 export vs local town pop | `lp ~ ltpop + ltpop_x_local + ldhchi | pym + sy` | ltpop |  | 0.023 (0.010) N=17,028 p=146 c=94 | 0.015 (0.012) N=23,630 p=147 c=94 | 0.023 (0.010) N=17,066 p=146 c=94 |
| 4 export vs local town pop | `lp ~ ltpop + ltpop_x_local + ldhchi | pym + sy` | ltpop_x_local |  | 0.031 (0.019) N=17,028 p=146 c=94 | -0.018 (0.020) N=23,630 p=147 c=94 | 0.033 (0.019) N=17,066 p=146 c=94 |
| 4 export vs local town pop | `lp ~ ltpop + ltpop_x_local | pym + cty` | ltpop | within county | 0.067 (0.054) N=17,036 p=147 c=93 | 0.059 (0.049) N=23,636 p=147 c=93 | 0.069 (0.054) N=17,074 p=147 c=93 |
| 4 export vs local town pop | `lp ~ ltpop + ltpop_x_local | pym + cty` | ltpop_x_local | within county | 0.015 (0.020) N=17,036 p=147 c=93 | -0.019 (0.020) N=23,636 p=147 c=93 | 0.016 (0.020) N=17,074 p=147 c=93 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | 0.023 (0.033) N=37,136 p=165 c=110 | 0.023 (0.033) N=27,220 p=165 c=110 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_local | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | 0.046 (0.023) N=37,136 p=165 c=110 | 0.046 (0.023) N=27,220 p=165 c=110 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_local_x_unl | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | -0.034 (0.031) N=37,136 p=165 c=110 | – |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_unl | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | -0.024 (0.037) N=37,136 p=165 c=110 | -0.024 (0.036) N=27,220 p=165 c=110 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop | within county; cells issue x product x side_labelled | – | -0.030 (0.033) N=37,133 p=162 c=107 | -0.033 (0.034) N=27,217 p=162 c=107 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_local | within county; cells issue x product x side_labelled | – | 0.080 (0.022) N=37,133 p=162 c=107 | 0.078 (0.021) N=27,217 p=162 c=107 |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_local_x_unl | within county; cells issue x product x side_labelled | – | -0.054 (0.029) N=37,133 p=162 c=107 | – |
| 4b label interaction 5 states | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_unl | within county; cells issue x product x side_labelled | – | -0.018 (0.023) N=37,133 p=162 c=107 | -0.008 (0.022) N=27,217 p=162 c=107 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | 0.025 (0.033) N=40,704 p=272 c=188 | 0.025 (0.033) N=30,048 p=272 c=188 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_local | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | 0.049 (0.023) N=40,704 p=272 c=188 | 0.049 (0.023) N=30,048 p=272 c=188 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_local_x_unl | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | -0.035 (0.031) N=40,704 p=272 c=188 | – |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu` | lcpop_x_unl | cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl | – | -0.025 (0.036) N=40,704 p=272 c=188 | -0.025 (0.036) N=30,048 p=272 c=188 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop | within county; cells issue x product x side_labelled | – | -0.031 (0.034) N=40,696 p=265 c=181 | -0.034 (0.034) N=30,040 p=265 c=181 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_local | within county; cells issue x product x side_labelled | – | 0.084 (0.022) N=40,696 p=265 c=181 | 0.082 (0.021) N=30,040 p=265 c=181 |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_local_x_unl | within county; cells issue x product x side_labelled | – | -0.054 (0.029) N=40,696 p=265 c=181 | – |
| 4b label interaction all | `lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty` | lcpop_x_unl | within county; cells issue x product x side_labelled | – | -0.019 (0.023) N=40,696 p=265 c=181 | -0.008 (0.022) N=30,040 p=265 c=181 |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + psyu` | lcpop | cross-section, prod x state x year x unl | – | 0.073 (0.024) N=17,334 p=196 c=142 | 0.073 (0.025) N=6,678 p=112 c=91 |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + psyu` | lcpop_x_unl | cross-section, prod x state x year x unl | – | -0.061 (0.031) N=17,334 p=196 c=142 | – |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + psyu + cty` | lcpop | within county | – | -0.013 (0.077) N=17,331 p=193 c=139 | 0.109 (0.074) N=6,668 p=104 c=84 |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + psyu + cty` | lcpop_x_unl | within county | – | -0.060 (0.040) N=17,331 p=193 c=139 | – |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + sy` | lcpop | cross-section | – | 0.055 (0.018) N=17,565 p=221 c=160 | 0.069 (0.025) N=6,770 p=123 c=98 |
| 4b local goods only | `lp ~ lcpop + lcpop_x_unl | pymu + sy` | lcpop_x_unl | cross-section | – | -0.035 (0.021) N=17,565 p=221 c=160 | – |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop | local labelled only; cross-section | – | 0.004 (0.016) N=27,749 p=166 c=110 | 0.004 (0.016) N=27,749 p=166 c=110 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop | local unlabelled (report_goods) only; cross-section | – | 0.004 (0.016) N=31,629 p=166 c=110 | 0.004 (0.016) N=21,713 p=166 c=110 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop_x_local | local labelled only; cross-section | – | 0.066 (0.024) N=27,749 p=166 c=110 | 0.066 (0.024) N=27,749 p=166 c=110 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop_x_local | local unlabelled (report_goods) only; cross-section | – | 0.008 (0.021) N=31,629 p=166 c=110 | – |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | local labelled only; within county | – | -0.028 (0.034) N=27,747 p=164 c=108 | -0.028 (0.034) N=27,747 p=164 c=108 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | local unlabelled (report_goods) only; within county | – | -0.038 (0.031) N=31,626 p=163 c=107 | -0.035 (0.031) N=21,710 p=163 c=107 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | local labelled only; within county | – | 0.080 (0.029) N=27,747 p=164 c=108 | 0.080 (0.029) N=27,747 p=164 c=108 |
| 4b local split 5 states | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | local unlabelled (report_goods) only; within county | – | 0.031 (0.020) N=31,626 p=163 c=107 | – |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop | local labelled only; cross-section | – | 0.003 (0.016) N=30,522 p=276 c=189 | 0.003 (0.016) N=30,522 p=276 c=189 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop | local unlabelled (report_goods) only; cross-section | – | 0.003 (0.016) N=34,500 p=271 c=184 | 0.003 (0.016) N=23,844 p=269 c=183 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop_x_local | local labelled only; cross-section | – | 0.071 (0.024) N=30,522 p=276 c=189 | 0.071 (0.024) N=30,522 p=276 c=189 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy` | lcpop_x_local | local unlabelled (report_goods) only; cross-section | – | 0.010 (0.021) N=34,500 p=271 c=184 | – |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | local labelled only; within county | – | -0.029 (0.034) N=30,515 p=270 c=183 | -0.029 (0.034) N=30,515 p=270 c=183 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop | local unlabelled (report_goods) only; within county | – | -0.040 (0.031) N=34,493 p=265 c=178 | -0.036 (0.031) N=23,837 p=263 c=177 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | local labelled only; within county | – | 0.084 (0.029) N=30,515 p=270 c=183 | 0.084 (0.029) N=30,515 p=270 c=183 |
| 4b local split all | `lp ~ lcpop + lcpop_x_local | pym + psy + cty` | lcpop_x_local | local unlabelled (report_goods) only; within county | – | 0.033 (0.020) N=34,493 p=265 c=178 | – |
