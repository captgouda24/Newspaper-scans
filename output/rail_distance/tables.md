Generated from results.csv (dataset 2026-12-16+main.0608525c4b+queue.683e5c8bda). coef x100 = % per 100 rail miles.

### pooled
| spec | sample | term | coef ×100 (SE) | N | towns | clusters | R² | within R² |
|---|---|---|---|---|---|---|---|---|
| a_lin | buy:west_nc | r_chi | -1.68 (0.54) | 66,348 | 237 | 197 | 0.977 | 0.017 |
| a_log | buy:west_nc | lr_chi | -8.60 (2.23) | 66,348 | 237 | 197 | 0.978 | 0.024 |
| a_crow_lin | buy:west_nc | c_chi | -1.83 (0.61) | 66,348 | 237 | 197 | 0.977 | 0.015 |
| a_crow_log | buy:west_nc | lc_chi | -8.44 (2.26) | 66,348 | 237 | 197 | 0.978 | 0.022 |
| a_rail_and_crow | buy:west_nc | r_chi | -4.62 (2.32) | 66,348 | 237 | 197 | 0.977 | 0.018 |
| a_rail_and_crow | buy:west_nc | c_chi | +3.39 (2.47) | 66,348 | 237 | 197 | 0.977 | 0.018 |
| a_ny | buy:west_nc | r_ny | -2.03 (0.59) | 58,754 | 230 | 190 | 0.979 | 0.027 |
| g_townFE | buy:west_nc | r_chi | -1.32 (2.38) | 66,343 | 237 | 197 | 0.981 | 0.000 |
| g_townFE_export_local | buy:west_nc | r_chi:C(export)[0] | -0.07 (2.53) | 66,343 | 237 | 197 | 0.981 | 0.003 |
| g_townFE_export_local | buy:west_nc | r_chi:C(export)[1] | -1.55 (2.44) | 66,343 | 237 | 197 | 0.981 | 0.003 |
| e_from1872 | buy:west_nc | r_chi | -1.67 (0.55) | 65,568 | 234 | 194 | 0.977 | 0.017 |
| b_gap_cm | buy:west_nc | r_chi | -1.71 (0.51) | 56,411 | 236 | 196 | 0.307 | 0.015 |
| b_gap_year_cm | buy:west_nc | r_chi | -1.92 (0.55) | 56,411 | 236 | 196 | 0.430 | 0.021 |
| c_near | buy:west_nc | r_near | +0.34 (1.05) | 66,348 | 237 | 197 | 0.977 | 0.000 |
| c_chi_and_near | buy:west_nc | r_chi | -2.03 (0.50) | 66,348 | 237 | 197 | 0.977 | 0.021 |
| c_chi_and_near | buy:west_nc | r_near | +1.79 (0.94) | 66,348 | 237 | 197 | 0.977 | 0.021 |
| c_chi_wagon | buy:west_nc | r_chi | -1.70 (0.55) | 66,348 | 237 | 197 | 0.977 | 0.017 |
| c_chi_wagon | buy:west_nc | wagon10 | +0.67 (1.46) | 66,348 | 237 | 197 | 0.977 | 0.017 |
| c_near_wagon | buy:west_nc | r_near | +0.32 (1.09) | 66,348 | 237 | 197 | 0.977 | 0.000 |
| c_near_wagon | buy:west_nc | wagon10 | +0.10 (1.58) | 66,348 | 237 | 197 | 0.977 | 0.000 |
| d_export_local | buy:west_nc | r_chi:C(export)[0] | -0.71 (0.55) | 66,348 | 237 | 197 | 0.977 | 0.019 |
| d_export_local | buy:west_nc | r_chi:C(export)[1] | -2.08 (0.72) | 66,348 | 237 | 197 | 0.977 | 0.019 |
| d_export_local_near | buy:west_nc | r_near:C(export)[0] | +1.79 (0.77) | 66,348 | 237 | 197 | 0.977 | 0.002 |
| d_export_local_near | buy:west_nc | r_near:C(export)[1] | -0.33 (1.40) | 66,348 | 237 | 197 | 0.977 | 0.002 |
| e_stateFE | buy:west_nc | r_chi | +0.67 (0.86) | 66,345 | 237 | 197 | 0.981 | 0.001 |
| e_stateFE_export_local | buy:west_nc | r_chi:C(export)[0] | +0.16 (0.94) | 66,345 | 237 | 197 | 0.981 | 0.001 |
| e_stateFE_export_local | buy:west_nc | r_chi:C(export)[1] | +0.90 (1.03) | 66,345 | 237 | 197 | 0.981 | 0.001 |
| e_no_stale | buy:west_nc | r_chi | -1.78 (0.54) | 63,605 | 234 | 194 | 0.978 | 0.019 |
| e_labelled_only | buy:west_nc | r_chi | -2.03 (0.69) | 49,103 | 237 | 197 | 0.979 | 0.029 |
| e_cluster_town | buy:west_nc | r_chi | -1.68 (0.54) | 66,348 | 237 | 237 | 0.977 | 0.017 |
| e_to1911 | buy:west_nc | r_chi | -1.67 (0.63) | 53,582 | 224 | 191 | 0.975 | 0.016 |
| e_gaez_base | buy:west_nc | r_chi | -0.61 (0.65) | 39,206 | 99 | 95 | 0.978 | 0.003 |
| e_gaez_ctrl | buy:west_nc | r_chi | -4.09 (0.85) | 39,206 | 99 | 95 | 0.979 | 0.045 |
| e_gaez_ctrl | buy:west_nc | nccpi | -12.63 (14.52) | 39,206 | 99 | 95 | 0.979 | 0.045 |
| e_gaez_ctrl | buy:west_nc | suit_corn | -0.32 (0.21) | 39,206 | 99 | 95 | 0.979 | 0.045 |
| e_gaez_ctrl | buy:west_nc | suit_oats | -0.59 (0.33) | 39,206 | 99 | 95 | 0.979 | 0.045 |
| a_lin | buy:east_nc | r_chi | +2.33 (1.27) | 32,161 | 68 | 64 | 0.978 | 0.010 |
| a_log | buy:east_nc | lr_chi | +6.29 (3.04) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| a_crow_lin | buy:east_nc | c_chi | +2.83 (1.52) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| a_crow_log | buy:east_nc | lc_chi | +5.41 (3.13) | 32,161 | 68 | 64 | 0.977 | 0.009 |
| a_rail_and_crow | buy:east_nc | r_chi | -0.13 (4.64) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| a_rail_and_crow | buy:east_nc | c_chi | +2.96 (5.59) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| a_ny | buy:east_nc | r_ny | -2.88 (1.06) | 24,972 | 62 | 59 | 0.979 | 0.021 |
| g_townFE | buy:east_nc | r_chi | -1.03 (7.24) | 32,161 | 68 | 64 | 0.981 | 0.000 |
| g_townFE_export_local | buy:east_nc | r_chi:C(export)[0] | -1.14 (7.79) | 32,161 | 68 | 64 | 0.981 | 0.000 |
| g_townFE_export_local | buy:east_nc | r_chi:C(export)[1] | -1.00 (7.12) | 32,161 | 68 | 64 | 0.981 | 0.000 |
| e_from1872 | buy:east_nc | r_chi | +2.28 (1.32) | 30,699 | 63 | 59 | 0.978 | 0.009 |
| b_gap_cm | buy:east_nc | r_chi | +3.82 (1.41) | 23,880 | 68 | 64 | 0.377 | 0.021 |
| b_gap_year_cm | buy:east_nc | r_chi | +2.44 (1.33) | 23,880 | 68 | 64 | 0.479 | 0.009 |
| c_near | buy:east_nc | r_near | +2.72 (1.99) | 32,161 | 68 | 64 | 0.977 | 0.009 |
| c_chi_and_near | buy:east_nc | r_chi | +1.63 (1.64) | 32,161 | 68 | 64 | 0.978 | 0.012 |
| c_chi_and_near | buy:east_nc | r_near | +1.66 (2.55) | 32,161 | 68 | 64 | 0.978 | 0.012 |
| c_chi_wagon | buy:east_nc | r_chi | +2.33 (1.29) | 32,161 | 68 | 64 | 0.978 | 0.010 |
| c_chi_wagon | buy:east_nc | wagon10 | +0.01 (1.95) | 32,161 | 68 | 64 | 0.978 | 0.010 |
| c_near_wagon | buy:east_nc | r_near | +2.73 (2.01) | 32,161 | 68 | 64 | 0.977 | 0.009 |
| c_near_wagon | buy:east_nc | wagon10 | -0.22 (1.80) | 32,161 | 68 | 64 | 0.977 | 0.009 |
| d_export_local | buy:east_nc | r_chi:C(export)[0] | +2.30 (1.74) | 32,161 | 68 | 64 | 0.978 | 0.010 |
| d_export_local | buy:east_nc | r_chi:C(export)[1] | +2.35 (1.40) | 32,161 | 68 | 64 | 0.978 | 0.010 |
| d_export_local_near | buy:east_nc | r_near:C(export)[0] | +0.70 (2.87) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| d_export_local_near | buy:east_nc | r_near:C(export)[1] | +3.56 (2.24) | 32,161 | 68 | 64 | 0.978 | 0.011 |
| e_stateFE | buy:east_nc | r_chi | +2.06 (1.29) | 32,160 | 68 | 64 | 0.978 | 0.007 |
| e_stateFE_export_local | buy:east_nc | r_chi:C(export)[0] | +1.06 (1.70) | 32,160 | 68 | 64 | 0.978 | 0.008 |
| e_stateFE_export_local | buy:east_nc | r_chi:C(export)[1] | +2.56 (1.46) | 32,160 | 68 | 64 | 0.978 | 0.008 |
| e_no_stale | buy:east_nc | r_chi | +2.57 (1.28) | 30,056 | 68 | 64 | 0.978 | 0.012 |
| e_labelled_only | buy:east_nc | r_chi | +2.31 (1.29) | 26,191 | 68 | 64 | 0.979 | 0.010 |
| e_cluster_town | buy:east_nc | r_chi | +2.33 (1.19) | 32,161 | 68 | 68 | 0.978 | 0.010 |
| e_to1911 | buy:east_nc | r_chi | +2.44 (1.39) | 26,130 | 62 | 59 | 0.974 | 0.012 |
| e_gaez_base | buy:east_nc | r_chi | +2.04 (1.33) | 31,514 | 60 | 56 | 0.978 | 0.007 |
| e_gaez_ctrl | buy:east_nc | r_chi | -0.37 (1.43) | 31,514 | 60 | 56 | 0.979 | 0.056 |
| e_gaez_ctrl | buy:east_nc | nccpi | -21.81 (13.76) | 31,514 | 60 | 56 | 0.979 | 0.056 |
| e_gaez_ctrl | buy:east_nc | suit_corn | +1.69 (0.33) | 31,514 | 60 | 56 | 0.979 | 0.056 |
| e_gaez_ctrl | buy:east_nc | suit_oats | -0.46 (0.11) | 31,514 | 60 | 56 | 0.979 | 0.056 |
| a_lin | buy:all_us | r_chi | +1.09 (0.36) | 116,992 | 920 | 726 | 0.958 | 0.013 |
| a_log | buy:all_us | lr_chi | +2.21 (1.93) | 116,992 | 920 | 726 | 0.958 | 0.002 |
| a_crow_lin | buy:all_us | c_chi | +0.72 (0.46) | 116,992 | 920 | 726 | 0.958 | 0.004 |
| a_crow_log | buy:all_us | lc_chi | +0.42 (1.86) | 116,992 | 920 | 726 | 0.958 | 0.000 |
| a_rail_and_crow | buy:all_us | r_chi | +11.48 (1.27) | 116,992 | 920 | 726 | 0.961 | 0.072 |
| a_rail_and_crow | buy:all_us | c_chi | -13.39 (1.54) | 116,992 | 920 | 726 | 0.961 | 0.072 |
| a_ny | buy:all_us | r_ny | -1.46 (0.18) | 96,857 | 861 | 672 | 0.967 | 0.062 |
| g_townFE | buy:all_us | r_chi | +1.40 (1.03) | 116,927 | 920 | 726 | 0.973 | 0.000 |
| g_townFE_export_local | buy:all_us | r_chi:C(export)[0] | +1.49 (1.04) | 116,927 | 920 | 726 | 0.973 | 0.000 |
| g_townFE_export_local | buy:all_us | r_chi:C(export)[1] | +1.38 (1.04) | 116,927 | 920 | 726 | 0.973 | 0.000 |
| e_from1872 | buy:all_us | r_chi | +0.87 (0.35) | 113,605 | 904 | 712 | 0.959 | 0.009 |
| b_gap_cm | buy:all_us | r_chi | +0.59 (0.35) | 93,309 | 899 | 712 | 0.270 | 0.003 |
| b_gap_year_cm | buy:all_us | r_chi | +0.59 (0.33) | 93,309 | 899 | 712 | 0.353 | 0.004 |
| c_near | buy:all_us | r_near | +3.04 (0.48) | 116,992 | 920 | 726 | 0.960 | 0.058 |
| c_chi_and_near | buy:all_us | r_chi | -2.53 (0.63) | 116,992 | 920 | 726 | 0.961 | 0.081 |
| c_chi_and_near | buy:all_us | r_near | +5.82 (0.74) | 116,992 | 920 | 726 | 0.961 | 0.081 |
| c_chi_wagon | buy:all_us | r_chi | +1.08 (0.37) | 116,992 | 920 | 726 | 0.958 | 0.013 |
| c_chi_wagon | buy:all_us | wagon10 | +0.16 (0.35) | 116,992 | 920 | 726 | 0.958 | 0.013 |
| c_near_wagon | buy:all_us | r_near | +3.08 (0.49) | 116,992 | 920 | 726 | 0.960 | 0.058 |
| c_near_wagon | buy:all_us | wagon10 | -0.31 (0.31) | 116,992 | 920 | 726 | 0.960 | 0.058 |
| d_export_local | buy:all_us | r_chi:C(export)[0] | +0.39 (0.33) | 116,992 | 920 | 726 | 0.959 | 0.016 |
| d_export_local | buy:all_us | r_chi:C(export)[1] | +1.41 (0.45) | 116,992 | 920 | 726 | 0.959 | 0.016 |
| d_export_local_near | buy:all_us | r_near:C(export)[0] | +1.39 (0.38) | 116,992 | 920 | 726 | 0.961 | 0.065 |
| d_export_local_near | buy:all_us | r_near:C(export)[1] | +3.73 (0.59) | 116,992 | 920 | 726 | 0.961 | 0.065 |
| e_stateFE | buy:all_us | r_chi | +1.91 (0.51) | 116,962 | 920 | 726 | 0.974 | 0.006 |
| e_stateFE_export_local | buy:all_us | r_chi:C(export)[0] | +1.22 (0.63) | 116,962 | 920 | 726 | 0.974 | 0.007 |
| e_stateFE_export_local | buy:all_us | r_chi:C(export)[1] | +2.22 (0.59) | 116,962 | 920 | 726 | 0.974 | 0.007 |
| e_no_stale | buy:all_us | r_chi | +1.13 (0.37) | 111,749 | 911 | 717 | 0.959 | 0.014 |
| e_labelled_only | buy:all_us | r_chi | +1.35 (0.41) | 90,509 | 914 | 720 | 0.958 | 0.021 |
| e_cluster_town | buy:all_us | r_chi | +1.09 (0.36) | 116,992 | 920 | 920 | 0.958 | 0.013 |
| e_to1911 | buy:all_us | r_chi | +1.54 (0.41) | 95,369 | 802 | 663 | 0.952 | 0.024 |
| e_gaez_base | buy:all_us | r_chi | -2.37 (0.49) | 71,138 | 160 | 152 | 0.970 | 0.034 |
| e_gaez_ctrl | buy:all_us | r_chi | -2.83 (0.75) | 71,138 | 160 | 152 | 0.973 | 0.115 |
| e_gaez_ctrl | buy:all_us | nccpi | -47.50 (8.93) | 71,138 | 160 | 152 | 0.973 | 0.115 |
| e_gaez_ctrl | buy:all_us | suit_corn | +0.03 (0.17) | 71,138 | 160 | 152 | 0.973 | 0.115 |
| e_gaez_ctrl | buy:all_us | suit_oats | +0.27 (0.13) | 71,138 | 160 | 152 | 0.973 | 0.115 |
| a_lin | sell:west_nc | r_chi | -0.11 (1.10) | 2,348 | 105 | 99 | 0.933 | 0.000 |
| a_log | sell:west_nc | lr_chi | -1.33 (4.19) | 2,348 | 105 | 99 | 0.933 | 0.000 |
| a_crow_lin | sell:west_nc | c_chi | -0.18 (1.30) | 2,348 | 105 | 99 | 0.933 | 0.000 |
| a_crow_log | sell:west_nc | lc_chi | -1.32 (4.38) | 2,348 | 105 | 99 | 0.933 | 0.000 |
| a_rail_and_crow | sell:west_nc | r_chi | +4.75 (10.70) | 2,348 | 105 | 99 | 0.933 | 0.001 |
| a_rail_and_crow | sell:west_nc | c_chi | -5.77 (12.84) | 2,348 | 105 | 99 | 0.933 | 0.001 |
| a_ny | sell:west_nc | r_ny | -1.50 (0.87) | 1,529 | 97 | 91 | 0.937 | 0.013 |
| g_townFE | sell:west_nc | r_chi | +19.84 (7.89) | 2,313 | 105 | 99 | 0.949 | 0.004 |
| g_townFE_export_local | sell:west_nc | r_chi:C(export)[0] | +18.48 (7.45) | 2,313 | 105 | 99 | 0.950 | 0.016 |
| g_townFE_export_local | sell:west_nc | r_chi:C(export)[1] | +14.26 (7.99) | 2,313 | 105 | 99 | 0.950 | 0.016 |
| e_from1872 | sell:west_nc | r_chi | -0.19 (1.13) | 2,256 | 101 | 95 | 0.931 | 0.000 |
| b_gap_cm | sell:west_nc | r_chi | -2.57 (0.97) | 2,324 | 93 | 89 | 0.372 | 0.022 |
| b_gap_year_cm | sell:west_nc | r_chi | -2.63 (0.76) | 2,277 | 93 | 89 | 0.594 | 0.023 |
| c_near | sell:west_nc | r_near | +3.58 (1.66) | 2,348 | 105 | 99 | 0.934 | 0.015 |
| c_chi_and_near | sell:west_nc | r_chi | -0.78 (0.83) | 2,348 | 105 | 99 | 0.935 | 0.018 |
| c_chi_and_near | sell:west_nc | r_near | +4.09 (1.61) | 2,348 | 105 | 99 | 0.935 | 0.018 |
| c_chi_wagon | sell:west_nc | r_chi | +0.20 (1.09) | 2,348 | 105 | 99 | 0.936 | 0.036 |
| c_chi_wagon | sell:west_nc | wagon10 | -7.67 (1.68) | 2,348 | 105 | 99 | 0.936 | 0.036 |
| c_near_wagon | sell:west_nc | r_near | +4.16 (1.40) | 2,348 | 105 | 99 | 0.937 | 0.056 |
| c_near_wagon | sell:west_nc | wagon10 | -8.17 (1.56) | 2,348 | 105 | 99 | 0.937 | 0.056 |
| d_export_local | sell:west_nc | r_chi:C(export)[0] | +0.76 (1.41) | 2,348 | 105 | 99 | 0.934 | 0.009 |
| d_export_local | sell:west_nc | r_chi:C(export)[1] | -2.18 (0.87) | 2,348 | 105 | 99 | 0.934 | 0.009 |
| d_export_local_near | sell:west_nc | r_near:C(export)[0] | +4.52 (2.01) | 2,348 | 105 | 99 | 0.935 | 0.018 |
| d_export_local_near | sell:west_nc | r_near:C(export)[1] | +0.45 (2.43) | 2,348 | 105 | 99 | 0.935 | 0.018 |
| e_stateFE | sell:west_nc | r_chi | +5.42 (2.33) | 2,332 | 105 | 99 | 0.943 | 0.026 |
| e_stateFE_export_local | sell:west_nc | r_chi:C(export)[0] | +5.99 (2.72) | 2,332 | 105 | 99 | 0.943 | 0.027 |
| e_stateFE_export_local | sell:west_nc | r_chi:C(export)[1] | +3.86 (2.59) | 2,332 | 105 | 99 | 0.943 | 0.027 |
| e_no_stale | sell:west_nc | r_chi | -0.05 (1.12) | 2,200 | 105 | 99 | 0.931 | 0.000 |
| e_labelled_only | sell:west_nc | r_chi | -0.11 (1.10) | 2,348 | 105 | 99 | 0.933 | 0.000 |
| e_cluster_town | sell:west_nc | r_chi | -0.11 (1.10) | 2,348 | 105 | 105 | 0.933 | 0.000 |
| e_to1911 | sell:west_nc | r_chi | +0.79 (1.16) | 1,858 | 82 | 81 | 0.924 | 0.003 |
| e_gaez_base | sell:west_nc | r_chi | -1.37 (0.91) | 1,825 | 62 | 61 | 0.936 | 0.009 |
| e_gaez_ctrl | sell:west_nc | r_chi | -4.74 (3.07) | 1,825 | 62 | 61 | 0.937 | 0.025 |
| e_gaez_ctrl | sell:west_nc | nccpi | +11.14 (19.92) | 1,825 | 62 | 61 | 0.937 | 0.025 |
| e_gaez_ctrl | sell:west_nc | suit_corn | -0.85 (0.60) | 1,825 | 62 | 61 | 0.937 | 0.025 |
| e_gaez_ctrl | sell:west_nc | suit_oats | -0.33 (0.53) | 1,825 | 62 | 61 | 0.937 | 0.025 |
| a_lin | sell:all_us | r_chi | +2.73 (0.34) | 11,901 | 355 | 337 | 0.893 | 0.103 |
| a_log | sell:all_us | lr_chi | +16.66 (2.58) | 11,901 | 355 | 337 | 0.891 | 0.086 |
| a_crow_lin | sell:all_us | c_chi | +3.81 (0.45) | 11,901 | 355 | 337 | 0.893 | 0.105 |
| a_crow_log | sell:all_us | lc_chi | +18.95 (2.70) | 11,901 | 355 | 337 | 0.891 | 0.089 |
| a_rail_and_crow | sell:all_us | r_chi | +0.88 (1.51) | 11,901 | 355 | 337 | 0.893 | 0.106 |
| a_rail_and_crow | sell:all_us | c_chi | +2.64 (2.00) | 11,901 | 355 | 337 | 0.893 | 0.106 |
| a_ny | sell:all_us | r_ny | -0.05 (0.46) | 7,387 | 305 | 290 | 0.898 | 0.000 |
| g_townFE | sell:all_us | r_chi | +4.76 (2.84) | 11,823 | 355 | 337 | 0.924 | 0.001 |
| g_townFE_export_local | sell:all_us | r_chi:C(export)[0] | +4.50 (2.82) | 11,823 | 355 | 337 | 0.925 | 0.008 |
| g_townFE_export_local | sell:all_us | r_chi:C(export)[1] | +5.87 (2.86) | 11,823 | 355 | 337 | 0.925 | 0.008 |
| e_from1872 | sell:all_us | r_chi | +2.57 (0.34) | 10,744 | 341 | 323 | 0.891 | 0.095 |
| b_gap_cm | sell:all_us | r_chi | +2.13 (0.41) | 6,271 | 311 | 301 | 0.302 | 0.061 |
| b_gap_year_cm | sell:all_us | r_chi | +2.24 (0.34) | 6,241 | 311 | 301 | 0.433 | 0.070 |
| c_near | sell:all_us | r_near | +3.44 (0.46) | 11,901 | 355 | 337 | 0.894 | 0.108 |
| c_chi_and_near | sell:all_us | r_chi | +1.07 (0.92) | 11,901 | 355 | 337 | 0.894 | 0.110 |
| c_chi_and_near | sell:all_us | r_near | +2.23 (1.18) | 11,901 | 355 | 337 | 0.894 | 0.110 |
| c_chi_wagon | sell:all_us | r_chi | +2.52 (0.36) | 11,901 | 355 | 337 | 0.894 | 0.107 |
| c_chi_wagon | sell:all_us | wagon10 | +0.72 (0.29) | 11,901 | 355 | 337 | 0.894 | 0.107 |
| c_near_wagon | sell:all_us | r_near | +3.20 (0.49) | 11,901 | 355 | 337 | 0.894 | 0.111 |
| c_near_wagon | sell:all_us | wagon10 | +0.62 (0.31) | 11,901 | 355 | 337 | 0.894 | 0.111 |
| d_export_local | sell:all_us | r_chi:C(export)[0] | +2.26 (0.34) | 11,901 | 355 | 337 | 0.894 | 0.109 |
| d_export_local | sell:all_us | r_chi:C(export)[1] | +3.67 (0.53) | 11,901 | 355 | 337 | 0.894 | 0.109 |
| d_export_local_near | sell:all_us | r_near:C(export)[0] | +2.75 (0.43) | 11,901 | 355 | 337 | 0.895 | 0.116 |
| d_export_local_near | sell:all_us | r_near:C(export)[1] | +4.81 (0.73) | 11,901 | 355 | 337 | 0.895 | 0.116 |
| e_stateFE | sell:all_us | r_chi | +4.41 (1.47) | 11,849 | 355 | 337 | 0.925 | 0.020 |
| e_stateFE_export_local | sell:all_us | r_chi:C(export)[0] | +2.90 (1.60) | 11,849 | 355 | 337 | 0.926 | 0.024 |
| e_stateFE_export_local | sell:all_us | r_chi:C(export)[1] | +7.36 (1.65) | 11,849 | 355 | 337 | 0.926 | 0.024 |
| e_no_stale | sell:all_us | r_chi | +2.75 (0.34) | 11,342 | 353 | 336 | 0.893 | 0.104 |
| e_labelled_only | sell:all_us | r_chi | +2.73 (0.34) | 11,901 | 355 | 337 | 0.893 | 0.103 |
| e_cluster_town | sell:all_us | r_chi | +2.73 (0.34) | 11,901 | 355 | 355 | 0.893 | 0.103 |
| e_to1911 | sell:all_us | r_chi | +2.84 (0.35) | 10,724 | 306 | 296 | 0.884 | 0.112 |
| e_gaez_base | sell:all_us | r_chi | -1.07 (1.33) | 7,346 | 111 | 107 | 0.923 | 0.003 |
| e_gaez_ctrl | sell:all_us | r_chi | +4.12 (3.24) | 7,346 | 111 | 107 | 0.926 | 0.042 |
| e_gaez_ctrl | sell:all_us | nccpi | +6.57 (17.24) | 7,346 | 111 | 107 | 0.926 | 0.042 |
| e_gaez_ctrl | sell:all_us | suit_corn | +1.22 (0.60) | 7,346 | 111 | 107 | 0.926 | 0.042 |
| e_gaez_ctrl | sell:all_us | suit_oats | -0.28 (0.30) | 7,346 | 111 | 107 | 0.926 | 0.042 |

### by product, buy:west_nc
| spec | product | term | coef ×100 (SE) | N | towns |
|---|---|---|---|---|---|
| a_lin | wheat | r_chi | -2.60 (0.54) | 10,402 | 218 |
| a_log | wheat | lr_chi | -11.10 (2.39) | 10,402 | 218 |
| a_lin | corn | r_chi | -3.46 (1.30) | 11,402 | 205 |
| a_log | corn | lr_chi | -17.70 (4.96) | 11,402 | 205 |
| a_lin | oats | r_chi | -1.15 (1.15) | 10,684 | 209 |
| a_log | oats | lr_chi | -7.46 (4.47) | 10,684 | 209 |
| a_lin | hogs_live | r_chi | -1.43 (0.36) | 8,796 | 185 |
| a_log | hogs_live | lr_chi | -6.27 (1.51) | 8,796 | 185 |
| a_lin | cattle | r_chi | -0.94 (0.84) | 5,162 | 151 |
| a_log | cattle | lr_chi | -3.39 (3.21) | 5,162 | 151 |
| a_lin | butter | r_chi | -2.55 (0.94) | 7,802 | 191 |
| a_log | butter | lr_chi | -13.31 (4.26) | 7,802 | 191 |
| a_lin | eggs | r_chi | -1.30 (0.49) | 7,988 | 188 |
| a_log | eggs | lr_chi | -7.03 (2.01) | 7,988 | 188 |
| a_lin | potatoes | r_chi | +3.63 (1.35) | 4,112 | 158 |
| a_log | potatoes | lr_chi | +15.48 (5.99) | 4,112 | 158 |
| a_ny | wheat | r_ny | -3.17 (0.41) | 8,851 | 209 |
| a_ny | corn | r_ny | -4.09 (1.42) | 9,939 | 199 |
| a_ny | oats | r_ny | -1.80 (1.44) | 9,285 | 204 |
| a_ny | hogs_live | r_ny | -1.45 (0.40) | 7,918 | 180 |
| a_ny | cattle | r_ny | -0.76 (0.91) | 4,468 | 143 |
| a_ny | butter | r_ny | -2.63 (0.96) | 7,221 | 184 |
| a_ny | eggs | r_ny | -1.34 (0.50) | 7,420 | 179 |
| a_ny | potatoes | r_ny | +2.88 (1.35) | 3,652 | 150 |
| b_gap_cm | wheat | r_chi | -2.73 (0.51) | 10,402 | 218 |
| b_gap_cm | corn | r_chi | -3.01 (1.21) | 11,402 | 205 |
| b_gap_cm | oats | r_chi | -1.22 (1.36) | 7,684 | 185 |
| b_gap_cm | hogs_live | r_chi | -0.63 (0.40) | 8,796 | 185 |
| b_gap_cm | cattle | r_chi | -0.29 (0.89) | 5,194 | 151 |
| b_gap_cm | butter | r_chi | -3.29 (1.24) | 5,397 | 158 |
| b_gap_cm | eggs | r_chi | -1.61 (0.55) | 4,940 | 148 |
| b_gap_cm | potatoes | r_chi | +3.12 (1.47) | 2,596 | 125 |
| c_near_wagon | wheat | r_near | -3.39 (0.84) | 10,402 | 218 |
| c_near_wagon | wheat | wagon10 | -0.76 (0.89) | 10,402 | 218 |
| c_near_wagon | corn | r_near | +1.30 (2.61) | 11,402 | 205 |
| c_near_wagon | corn | wagon10 | +3.86 (3.64) | 11,402 | 205 |
| c_near_wagon | oats | r_near | +1.33 (2.43) | 10,684 | 209 |
| c_near_wagon | oats | wagon10 | +4.21 (2.32) | 10,684 | 209 |
| c_near_wagon | hogs_live | r_near | +0.10 (0.66) | 8,796 | 185 |
| c_near_wagon | hogs_live | wagon10 | -2.17 (0.89) | 8,796 | 185 |
| c_near_wagon | cattle | r_near | -3.60 (1.60) | 5,162 | 151 |
| c_near_wagon | cattle | wagon10 | -4.53 (1.41) | 5,162 | 151 |
| c_near_wagon | butter | r_near | +1.94 (1.20) | 7,802 | 191 |
| c_near_wagon | butter | wagon10 | -1.79 (1.46) | 7,802 | 191 |
| c_near_wagon | eggs | r_near | +1.11 (0.74) | 7,988 | 188 |
| c_near_wagon | eggs | wagon10 | +1.19 (0.93) | 7,988 | 188 |
| c_near_wagon | potatoes | r_near | +4.05 (2.19) | 4,112 | 158 |
| c_near_wagon | potatoes | wagon10 | -5.39 (3.03) | 4,112 | 158 |
| e_stateFE | wheat | r_chi | -2.64 (0.45) | 10,402 | 218 |
| e_stateFE | corn | r_chi | +2.27 (2.12) | 11,402 | 205 |
| e_stateFE | oats | r_chi | +4.51 (1.59) | 10,684 | 209 |
| e_stateFE | hogs_live | r_chi | -0.97 (0.53) | 8,796 | 185 |
| e_stateFE | cattle | r_chi | -0.21 (2.17) | 5,161 | 151 |
| e_stateFE | butter | r_chi | -0.08 (1.29) | 7,802 | 191 |
| e_stateFE | eggs | r_chi | +0.22 (0.79) | 7,987 | 188 |
| e_stateFE | potatoes | r_chi | +0.51 (2.04) | 4,111 | 158 |
| e_gaez_base | wheat | r_chi | -1.26 (0.64) | 5,899 | 87 |
| e_gaez_ctrl | wheat | r_chi | -4.04 (0.88) | 5,899 | 87 |
| e_gaez_ctrl | wheat | nccpi | -24.23 (11.00) | 5,899 | 87 |
| e_gaez_ctrl | wheat | suit_corn | -0.50 (0.17) | 5,899 | 87 |
| e_gaez_ctrl | wheat | suit_oats | +0.51 (0.39) | 5,899 | 87 |
| e_gaez_base | corn | r_chi | -1.60 (1.56) | 7,080 | 91 |
| e_gaez_ctrl | corn | r_chi | -8.48 (1.26) | 7,080 | 91 |
| e_gaez_ctrl | corn | nccpi | -42.53 (17.98) | 7,080 | 91 |
| e_gaez_ctrl | corn | suit_corn | -0.37 (0.37) | 7,080 | 91 |
| e_gaez_ctrl | corn | suit_oats | -1.47 (0.64) | 7,080 | 91 |
| e_gaez_base | oats | r_chi | +0.70 (1.49) | 6,245 | 84 |
| e_gaez_ctrl | oats | r_chi | -5.53 (1.32) | 6,245 | 84 |
| e_gaez_ctrl | oats | nccpi | -34.96 (16.99) | 6,245 | 84 |
| e_gaez_ctrl | oats | suit_corn | -0.26 (0.29) | 6,245 | 84 |
| e_gaez_ctrl | oats | suit_oats | -1.62 (0.57) | 6,245 | 84 |

### by product, buy:east_nc
| spec | product | term | coef ×100 (SE) | N | towns |
|---|---|---|---|---|---|
| a_lin | wheat | r_chi | +2.04 (0.60) | 5,507 | 65 |
| a_log | wheat | lr_chi | +4.97 (1.42) | 5,507 | 65 |
| a_lin | corn | r_chi | +5.83 (2.53) | 5,183 | 67 |
| a_log | corn | lr_chi | +14.86 (6.44) | 5,183 | 67 |
| a_lin | oats | r_chi | +3.68 (1.64) | 5,498 | 64 |
| a_log | oats | lr_chi | +9.97 (3.81) | 5,498 | 64 |
| a_lin | hogs_live | r_chi | -3.99 (2.14) | 2,264 | 51 |
| a_log | hogs_live | lr_chi | -8.43 (5.76) | 2,264 | 51 |
| a_lin | cattle | r_chi | -3.27 (2.86) | 1,841 | 47 |
| a_log | cattle | lr_chi | -5.95 (6.62) | 1,841 | 47 |
| a_lin | butter | r_chi | +0.76 (2.87) | 4,100 | 59 |
| a_log | butter | lr_chi | +2.24 (7.34) | 4,100 | 59 |
| a_lin | eggs | r_chi | +1.81 (1.79) | 4,262 | 57 |
| a_log | eggs | lr_chi | +4.94 (4.54) | 4,262 | 57 |
| a_lin | potatoes | r_chi | +4.82 (2.77) | 3,506 | 50 |
| a_log | potatoes | lr_chi | +12.61 (5.52) | 3,506 | 50 |
| a_ny | wheat | r_ny | -1.16 (0.47) | 4,128 | 58 |
| a_ny | corn | r_ny | -4.42 (3.24) | 3,776 | 59 |
| a_ny | oats | r_ny | +0.39 (1.68) | 4,116 | 57 |
| a_ny | hogs_live | r_ny | +0.93 (1.58) | 1,790 | 45 |
| a_ny | cattle | r_ny | +4.34 (3.46) | 1,594 | 40 |
| a_ny | butter | r_ny | -5.08 (2.17) | 3,366 | 51 |
| a_ny | eggs | r_ny | -3.91 (0.96) | 3,440 | 49 |
| a_ny | potatoes | r_ny | -8.80 (2.79) | 2,762 | 41 |
| b_gap_cm | wheat | r_chi | +4.55 (0.83) | 5,511 | 65 |
| b_gap_cm | corn | r_chi | +6.80 (2.73) | 5,187 | 67 |
| b_gap_cm | oats | r_chi | +4.72 (1.99) | 2,890 | 36 |
| b_gap_cm | hogs_live | r_chi | -3.09 (1.54) | 2,323 | 51 |
| b_gap_cm | cattle | r_chi | +2.02 (2.61) | 1,920 | 47 |
| b_gap_cm | butter | r_chi | +0.76 (5.59) | 2,150 | 31 |
| b_gap_cm | eggs | r_chi | +2.45 (2.51) | 1,933 | 29 |
| b_gap_cm | potatoes | r_chi | +10.05 (3.35) | 1,966 | 30 |
| c_near_wagon | wheat | r_near | +1.50 (0.73) | 5,507 | 65 |
| c_near_wagon | wheat | wagon10 | +0.15 (1.36) | 5,507 | 65 |
| c_near_wagon | corn | r_near | +6.39 (3.80) | 5,183 | 67 |
| c_near_wagon | corn | wagon10 | +2.19 (3.23) | 5,183 | 67 |
| c_near_wagon | oats | r_near | +7.88 (2.96) | 5,498 | 64 |
| c_near_wagon | oats | wagon10 | -3.22 (3.27) | 5,498 | 64 |
| c_near_wagon | hogs_live | r_near | -3.57 (2.12) | 2,264 | 51 |
| c_near_wagon | hogs_live | wagon10 | -7.29 (6.12) | 2,264 | 51 |
| c_near_wagon | cattle | r_near | +1.04 (5.07) | 1,841 | 47 |
| c_near_wagon | cattle | wagon10 | -1.21 (9.15) | 1,841 | 47 |
| c_near_wagon | butter | r_near | +2.35 (4.09) | 4,100 | 59 |
| c_near_wagon | butter | wagon10 | -0.55 (3.05) | 4,100 | 59 |
| c_near_wagon | eggs | r_near | +3.91 (2.46) | 4,262 | 57 |
| c_near_wagon | eggs | wagon10 | +0.34 (1.61) | 4,262 | 57 |
| c_near_wagon | potatoes | r_near | -5.70 (4.13) | 3,506 | 50 |
| c_near_wagon | potatoes | wagon10 | +2.66 (1.91) | 3,506 | 50 |
| e_stateFE | wheat | r_chi | +1.83 (0.59) | 5,507 | 65 |
| e_stateFE | corn | r_chi | +6.09 (2.96) | 5,183 | 67 |
| e_stateFE | oats | r_chi | +4.32 (1.40) | 5,498 | 64 |
| e_stateFE | hogs_live | r_chi | -3.95 (2.36) | 2,264 | 51 |
| e_stateFE | cattle | r_chi | -2.12 (3.83) | 1,841 | 47 |
| e_stateFE | butter | r_chi | +1.36 (2.72) | 4,100 | 59 |
| e_stateFE | eggs | r_chi | +1.87 (1.56) | 4,262 | 57 |
| e_stateFE | potatoes | r_chi | -0.41 (2.20) | 3,505 | 50 |
| e_gaez_base | wheat | r_chi | +1.83 (0.63) | 5,378 | 57 |
| e_gaez_ctrl | wheat | r_chi | +1.59 (0.63) | 5,378 | 57 |
| e_gaez_ctrl | wheat | nccpi | -0.08 (5.58) | 5,378 | 57 |
| e_gaez_ctrl | wheat | suit_corn | +0.71 (0.21) | 5,378 | 57 |
| e_gaez_ctrl | wheat | suit_oats | -0.25 (0.08) | 5,378 | 57 |
| e_gaez_base | corn | r_chi | +5.71 (2.89) | 5,074 | 59 |
| e_gaez_ctrl | corn | r_chi | -1.87 (5.25) | 5,074 | 59 |
| e_gaez_ctrl | corn | nccpi | -69.29 (34.79) | 5,074 | 59 |
| e_gaez_ctrl | corn | suit_corn | +2.30 (1.26) | 5,074 | 59 |
| e_gaez_ctrl | corn | suit_oats | -0.40 (0.50) | 5,074 | 59 |
| e_gaez_base | oats | r_chi | +2.98 (1.75) | 5,388 | 56 |
| e_gaez_ctrl | oats | r_chi | -1.05 (2.38) | 5,388 | 56 |
| e_gaez_ctrl | oats | nccpi | -42.98 (21.09) | 5,388 | 56 |
| e_gaez_ctrl | oats | suit_corn | +1.62 (0.54) | 5,388 | 56 |
| e_gaez_ctrl | oats | suit_oats | -0.63 (0.26) | 5,388 | 56 |

### by product, buy:all_us
| spec | product | term | coef ×100 (SE) | N | towns |
|---|---|---|---|---|---|
| a_lin | wheat | r_chi | -0.35 (0.37) | 19,174 | 660 |
| a_log | wheat | lr_chi | -4.47 (1.94) | 19,174 | 660 |
| a_lin | corn | r_chi | +3.24 (0.65) | 20,933 | 745 |
| a_log | corn | lr_chi | +9.81 (3.63) | 20,933 | 745 |
| a_lin | oats | r_chi | +2.43 (0.57) | 19,737 | 668 |
| a_log | oats | lr_chi | +8.30 (3.17) | 19,737 | 668 |
| a_lin | hogs_live | r_chi | +0.55 (0.68) | 12,313 | 462 |
| a_log | hogs_live | lr_chi | +0.52 (2.94) | 12,313 | 462 |
| a_lin | cattle | r_chi | -0.67 (0.41) | 7,864 | 375 |
| a_log | cattle | lr_chi | -4.28 (2.25) | 7,864 | 375 |
| a_lin | butter | r_chi | -0.04 (0.44) | 13,854 | 592 |
| a_log | butter | lr_chi | -3.67 (2.11) | 13,854 | 592 |
| a_lin | eggs | r_chi | -0.50 (0.42) | 14,435 | 615 |
| a_log | eggs | lr_chi | -6.61 (1.70) | 14,435 | 615 |
| a_lin | potatoes | r_chi | +2.59 (0.67) | 8,682 | 409 |
| a_log | potatoes | lr_chi | +14.11 (3.43) | 8,682 | 409 |
| a_ny | wheat | r_ny | -1.90 (0.20) | 15,144 | 610 |
| a_ny | corn | r_ny | -2.41 (0.42) | 16,533 | 688 |
| a_ny | oats | r_ny | -1.70 (0.29) | 15,675 | 616 |
| a_ny | hogs_live | r_ny | -0.77 (0.18) | 10,763 | 441 |
| a_ny | cattle | r_ny | -0.78 (0.33) | 6,805 | 352 |
| a_ny | butter | r_ny | -1.27 (0.30) | 12,142 | 545 |
| a_ny | eggs | r_ny | -1.57 (0.25) | 12,631 | 568 |
| a_ny | potatoes | r_ny | +0.63 (0.49) | 7,164 | 362 |
| b_gap_cm | wheat | r_chi | -0.54 (0.38) | 19,174 | 660 |
| b_gap_cm | corn | r_chi | +3.39 (0.71) | 20,933 | 745 |
| b_gap_cm | oats | r_chi | +0.23 (0.47) | 11,751 | 501 |
| b_gap_cm | hogs_live | r_chi | +0.49 (0.64) | 12,313 | 462 |
| b_gap_cm | cattle | r_chi | -0.62 (0.41) | 7,873 | 375 |
| b_gap_cm | butter | r_chi | -1.35 (0.58) | 8,522 | 419 |
| b_gap_cm | eggs | r_chi | -1.53 (0.48) | 7,796 | 416 |
| b_gap_cm | potatoes | r_chi | +2.77 (0.88) | 4,947 | 291 |
| c_near_wagon | wheat | r_near | +1.09 (0.46) | 19,174 | 660 |
| c_near_wagon | wheat | wagon10 | -0.18 (0.24) | 19,174 | 660 |
| c_near_wagon | corn | r_near | +7.59 (0.65) | 20,933 | 745 |
| c_near_wagon | corn | wagon10 | -1.42 (1.71) | 20,933 | 745 |
| c_near_wagon | oats | r_near | +5.27 (0.79) | 19,737 | 668 |
| c_near_wagon | oats | wagon10 | -0.50 (0.32) | 19,737 | 668 |
| c_near_wagon | hogs_live | r_near | +1.39 (0.85) | 12,313 | 462 |
| c_near_wagon | hogs_live | wagon10 | -2.29 (1.18) | 12,313 | 462 |
| c_near_wagon | cattle | r_near | -0.59 (0.50) | 7,864 | 375 |
| c_near_wagon | cattle | wagon10 | -3.96 (2.01) | 7,864 | 375 |
| c_near_wagon | butter | r_near | +1.50 (0.50) | 13,854 | 592 |
| c_near_wagon | butter | wagon10 | +0.75 (0.66) | 13,854 | 592 |
| c_near_wagon | eggs | r_near | +0.59 (0.45) | 14,435 | 615 |
| c_near_wagon | eggs | wagon10 | +1.22 (0.94) | 14,435 | 615 |
| c_near_wagon | potatoes | r_near | +2.53 (0.93) | 8,682 | 409 |
| c_near_wagon | potatoes | wagon10 | -0.59 (0.99) | 8,682 | 409 |
| e_stateFE | wheat | r_chi | -0.06 (0.45) | 19,171 | 660 |
| e_stateFE | corn | r_chi | +4.23 (1.14) | 20,932 | 745 |
| e_stateFE | oats | r_chi | +4.26 (0.89) | 19,735 | 668 |
| e_stateFE | hogs_live | r_chi | -0.64 (0.57) | 12,309 | 462 |
| e_stateFE | cattle | r_chi | +0.18 (1.64) | 7,856 | 375 |
| e_stateFE | butter | r_chi | +1.23 (0.86) | 13,849 | 592 |
| e_stateFE | eggs | r_chi | +1.18 (0.55) | 14,432 | 615 |
| e_stateFE | potatoes | r_chi | +1.28 (1.31) | 8,678 | 409 |
| e_gaez_base | wheat | r_chi | -4.35 (0.51) | 11,305 | 145 |
| e_gaez_ctrl | wheat | r_chi | -4.55 (0.71) | 11,305 | 145 |
| e_gaez_ctrl | wheat | nccpi | -57.09 (8.01) | 11,305 | 145 |
| e_gaez_ctrl | wheat | suit_corn | -0.15 (0.16) | 11,305 | 145 |
| e_gaez_ctrl | wheat | suit_oats | +0.62 (0.11) | 11,305 | 145 |
| e_gaez_base | corn | r_chi | -3.93 (1.15) | 12,185 | 151 |
| e_gaez_ctrl | corn | r_chi | -5.52 (1.48) | 12,185 | 151 |
| e_gaez_ctrl | corn | nccpi | -94.53 (11.11) | 12,185 | 151 |
| e_gaez_ctrl | corn | suit_corn | -0.02 (0.29) | 12,185 | 151 |
| e_gaez_ctrl | corn | suit_oats | +0.43 (0.30) | 12,185 | 151 |
| e_gaez_base | oats | r_chi | -2.50 (1.00) | 11,667 | 141 |
| e_gaez_ctrl | oats | r_chi | -4.63 (1.08) | 11,667 | 141 |
| e_gaez_ctrl | oats | nccpi | -84.23 (10.07) | 11,667 | 141 |
| e_gaez_ctrl | oats | suit_corn | -0.02 (0.25) | 11,667 | 141 |
| e_gaez_ctrl | oats | suit_oats | +0.16 (0.17) | 11,667 | 141 |

### by product, sell:west_nc
| spec | product | term | coef ×100 (SE) | N | towns |
|---|---|---|---|---|---|
| a_lin | wheat | r_chi | -2.72 (2.80) | 58 | 36 |
| a_log | wheat | lr_chi | -14.41 (12.68) | 58 | 36 |
| a_lin | corn | r_chi | -3.52 (1.39) | 443 | 48 |
| a_log | corn | lr_chi | -18.21 (6.00) | 443 | 48 |
| a_lin | oats | r_chi | +0.97 (1.49) | 140 | 41 |
| a_log | oats | lr_chi | +4.53 (6.83) | 140 | 41 |
| a_lin | hogs_live | r_chi | -13.83 (18.00) | 16 | 27 |
| a_log | hogs_live | lr_chi | -46.75 (47.32) | 16 | 27 |
| a_lin | cattle | r_chi | -10.73 (1.50) | 21 | 21 |
| a_log | cattle | lr_chi | -63.58 (7.73) | 21 | 21 |
| a_lin | butter | r_chi | -0.90 (1.75) | 656 | 68 |
| a_log | butter | lr_chi | -3.82 (6.81) | 656 | 68 |
| a_lin | eggs | r_chi | +0.01 (1.23) | 531 | 58 |
| a_log | eggs | lr_chi | -1.71 (4.13) | 531 | 58 |
| a_lin | potatoes | r_chi | +3.67 (2.10) | 483 | 64 |
| a_log | potatoes | lr_chi | +13.48 (7.69) | 483 | 64 |
| a_ny | wheat | r_ny | -2.93 (5.69) | 24 | 32 |
| a_ny | corn | r_ny | -2.83 (1.29) | 310 | 42 |
| a_ny | oats | r_ny | +0.37 (1.22) | 107 | 36 |
| a_ny | hogs_live | r_ny | -0.67 (4.54) | 16 | 23 |
| a_ny | cattle | r_ny | -16.52 (7.96) | 8 | 18 |
| a_ny | butter | r_ny | -2.49 (1.75) | 427 | 61 |
| a_ny | eggs | r_ny | -0.52 (1.99) | 318 | 49 |
| a_ny | potatoes | r_ny | -0.56 (1.64) | 319 | 55 |
| b_gap_cm | wheat | r_chi | -3.66 (4.25) | 219 | 36 |
| b_gap_cm | corn | r_chi | -2.52 (1.98) | 686 | 48 |
| b_gap_cm | oats | r_chi | -0.04 (0.93) | 229 | 23 |
| b_gap_cm | hogs_live | r_chi | -6.87 (2.99) | 97 | 27 |
| b_gap_cm | cattle | r_chi | -5.67 (3.17) | 94 | 21 |
| b_gap_cm | butter | r_chi | -5.78 (2.76) | 342 | 27 |
| b_gap_cm | eggs | r_chi | -5.05 (1.42) | 266 | 20 |
| b_gap_cm | potatoes | r_chi | +0.32 (2.07) | 391 | 43 |
| c_near_wagon | wheat | r_near | -0.46 (5.64) | 58 | 36 |
| c_near_wagon | wheat | wagon10 | -11.92 (1.32) | 58 | 36 |
| c_near_wagon | corn | r_near | -0.64 (3.03) | 443 | 48 |
| c_near_wagon | corn | wagon10 | -64.32 (22.52) | 443 | 48 |
| c_near_wagon | oats | r_near | +1.81 (4.24) | 140 | 41 |
| c_near_wagon | oats | wagon10 | +1.36 (115.48) | 140 | 41 |
| c_near_wagon | hogs_live | r_near | +44.88 (20.69) | 16 | 27 |
| c_near_wagon | hogs_live | wagon10 | +445.86 (21.15) | 16 | 27 |
| c_near_wagon | cattle | r_near | -13.71 (1.80) | 21 | 21 |
| c_near_wagon | cattle | wagon10 | +1.46 (0.53) | 21 | 21 |
| c_near_wagon | butter | r_near | +4.78 (3.00) | 656 | 68 |
| c_near_wagon | butter | wagon10 | -7.65 (1.50) | 656 | 68 |
| c_near_wagon | eggs | r_near | +4.98 (1.91) | 531 | 58 |
| c_near_wagon | eggs | wagon10 | -8.08 (1.75) | 531 | 58 |
| c_near_wagon | potatoes | r_near | +6.58 (4.22) | 483 | 64 |
| c_near_wagon | potatoes | wagon10 | -34.17 (12.22) | 483 | 64 |
| e_stateFE | wheat | r_chi | -0.67 (6.04) | 56 | 36 |
| e_stateFE | corn | r_chi | +5.75 (3.74) | 443 | 48 |
| e_stateFE | oats | r_chi | +1.66 (3.76) | 140 | 41 |
| e_stateFE | hogs_live | r_chi | -505.49 (0.00) | 12 | 27 |
| e_stateFE | cattle | r_chi | -10.88 (3.12) | 17 | 21 |
| e_stateFE | butter | r_chi | +8.32 (2.59) | 654 | 68 |
| e_stateFE | eggs | r_chi | +2.82 (4.17) | 529 | 58 |
| e_stateFE | potatoes | r_chi | +5.90 (4.82) | 481 | 64 |
| e_gaez_base | wheat | r_chi | -3.34 (2.09) | 41 | 25 |
| e_gaez_ctrl | wheat | r_chi | -0.87 (5.76) | 41 | 25 |
| e_gaez_ctrl | wheat | nccpi | -136.38 (49.20) | 41 | 25 |
| e_gaez_ctrl | wheat | suit_corn | +0.67 (1.78) | 41 | 25 |
| e_gaez_ctrl | wheat | suit_oats | +1.91 (2.27) | 41 | 25 |
| e_gaez_base | corn | r_chi | -3.28 (1.74) | 353 | 33 |
| e_gaez_ctrl | corn | r_chi | -17.83 (7.13) | 353 | 33 |
| e_gaez_ctrl | corn | nccpi | -20.01 (25.57) | 353 | 33 |
| e_gaez_ctrl | corn | suit_corn | -1.68 (1.88) | 353 | 33 |
| e_gaez_ctrl | corn | suit_oats | -2.81 (1.21) | 353 | 33 |
| e_gaez_base | oats | r_chi | -0.10 (0.96) | 100 | 26 |
| e_gaez_ctrl | oats | r_chi | +2.41 (7.07) | 100 | 26 |
| e_gaez_ctrl | oats | nccpi | +62.55 (50.05) | 100 | 26 |
| e_gaez_ctrl | oats | suit_corn | +0.39 (1.79) | 100 | 26 |
| e_gaez_ctrl | oats | suit_oats | -1.72 (1.89) | 100 | 26 |

### by product, sell:all_us
| spec | product | term | coef ×100 (SE) | N | towns |
|---|---|---|---|---|---|
| a_lin | wheat | r_chi | +2.04 (0.99) | 708 | 128 |
| a_log | wheat | lr_chi | +11.71 (7.41) | 708 | 128 |
| a_lin | corn | r_chi | +4.62 (0.76) | 1,894 | 194 |
| a_log | corn | lr_chi | +27.56 (5.67) | 1,894 | 194 |
| a_lin | oats | r_chi | +3.66 (0.52) | 1,403 | 172 |
| a_log | oats | lr_chi | +22.54 (3.88) | 1,403 | 172 |
| a_lin | hogs_live | r_chi | +0.65 (2.14) | 39 | 53 |
| a_log | hogs_live | lr_chi | +21.72 (25.79) | 39 | 53 |
| a_lin | cattle | r_chi | -6.22 (3.06) | 33 | 40 |
| a_log | cattle | lr_chi | -34.91 (22.68) | 33 | 40 |
| a_lin | butter | r_chi | +2.32 (0.43) | 2,894 | 240 |
| a_log | butter | lr_chi | +14.07 (2.96) | 2,894 | 240 |
| a_lin | eggs | r_chi | +2.43 (0.65) | 2,585 | 225 |
| a_log | eggs | lr_chi | +13.58 (4.36) | 2,585 | 225 |
| a_lin | potatoes | r_chi | +1.99 (0.62) | 2,345 | 221 |
| a_log | potatoes | lr_chi | +13.67 (4.47) | 2,345 | 221 |
| a_ny | wheat | r_ny | -1.23 (1.02) | 379 | 105 |
| a_ny | corn | r_ny | -0.14 (0.92) | 1,174 | 159 |
| a_ny | oats | r_ny | -1.00 (0.44) | 854 | 140 |
| a_ny | hogs_live | r_ny | -2.09 (1.78) | 31 | 44 |
| a_ny | cattle | r_ny | -2.87 (2.86) | 16 | 34 |
| a_ny | butter | r_ny | +0.31 (0.34) | 1,841 | 204 |
| a_ny | eggs | r_ny | -0.60 (0.57) | 1,647 | 194 |
| a_ny | potatoes | r_ny | +1.15 (0.45) | 1,445 | 188 |
| b_gap_cm | wheat | r_chi | +2.03 (1.11) | 900 | 128 |
| b_gap_cm | corn | r_chi | +4.17 (0.52) | 2,033 | 194 |
| b_gap_cm | oats | r_chi | +1.49 (0.44) | 565 | 90 |
| b_gap_cm | hogs_live | r_chi | +1.47 (1.82) | 166 | 53 |
| b_gap_cm | cattle | r_chi | -4.75 (3.35) | 148 | 40 |
| b_gap_cm | butter | r_chi | +1.05 (0.51) | 867 | 108 |
| b_gap_cm | eggs | r_chi | +1.54 (0.47) | 755 | 99 |
| b_gap_cm | potatoes | r_chi | +0.93 (1.42) | 837 | 124 |
| c_near_wagon | wheat | r_near | +1.63 (1.17) | 708 | 128 |
| c_near_wagon | wheat | wagon10 | +1.14 (0.59) | 708 | 128 |
| c_near_wagon | corn | r_near | +6.77 (1.24) | 1,894 | 194 |
| c_near_wagon | corn | wagon10 | -6.04 (7.63) | 1,894 | 194 |
| c_near_wagon | oats | r_near | +3.96 (0.97) | 1,403 | 172 |
| c_near_wagon | oats | wagon10 | +0.67 (0.49) | 1,403 | 172 |
| c_near_wagon | hogs_live | r_near | +2.15 (2.55) | 39 | 53 |
| c_near_wagon | hogs_live | wagon10 | +173.94 (136.21) | 39 | 53 |
| c_near_wagon | cattle | r_near | -6.58 (1.94) | 33 | 40 |
| c_near_wagon | cattle | wagon10 | +0.26 (2.16) | 33 | 40 |
| c_near_wagon | butter | r_near | +2.61 (0.61) | 2,894 | 240 |
| c_near_wagon | butter | wagon10 | +0.68 (0.44) | 2,894 | 240 |
| c_near_wagon | eggs | r_near | +1.91 (0.64) | 2,585 | 225 |
| c_near_wagon | eggs | wagon10 | +1.93 (0.55) | 2,585 | 225 |
| c_near_wagon | potatoes | r_near | +2.92 (0.74) | 2,345 | 221 |
| c_near_wagon | potatoes | wagon10 | -0.41 (0.38) | 2,345 | 221 |
| e_stateFE | wheat | r_chi | +3.66 (2.18) | 698 | 128 |
| e_stateFE | corn | r_chi | +9.67 (2.25) | 1,890 | 194 |
| e_stateFE | oats | r_chi | +5.38 (1.86) | 1,398 | 172 |
| e_stateFE | hogs_live | r_chi | +42.24 (6.64) | 35 | 53 |
| e_stateFE | cattle | r_chi | -10.88 (3.20) | 21 | 40 |
| e_stateFE | butter | r_chi | +4.26 (1.77) | 2,888 | 240 |
| e_stateFE | eggs | r_chi | +1.06 (1.51) | 2,579 | 225 |
| e_stateFE | potatoes | r_chi | +3.25 (2.35) | 2,340 | 221 |
| e_gaez_base | wheat | r_chi | -0.39 (1.69) | 394 | 52 |
| e_gaez_ctrl | wheat | r_chi | +7.68 (3.58) | 394 | 52 |
| e_gaez_ctrl | wheat | nccpi | +2.38 (23.07) | 394 | 52 |
| e_gaez_ctrl | wheat | suit_corn | +1.35 (0.84) | 394 | 52 |
| e_gaez_ctrl | wheat | suit_oats | +0.28 (0.68) | 394 | 52 |
| e_gaez_base | corn | r_chi | -5.26 (2.76) | 1,091 | 66 |
| e_gaez_ctrl | corn | r_chi | +0.76 (5.88) | 1,091 | 66 |
| e_gaez_ctrl | corn | nccpi | -64.13 (40.62) | 1,091 | 66 |
| e_gaez_ctrl | corn | suit_corn | +2.64 (1.35) | 1,091 | 66 |
| e_gaez_ctrl | corn | suit_oats | -1.30 (0.85) | 1,091 | 66 |
| e_gaez_base | oats | r_chi | -1.37 (1.71) | 790 | 58 |
| e_gaez_ctrl | oats | r_chi | +9.83 (3.25) | 790 | 58 |
| e_gaez_ctrl | oats | nccpi | +20.85 (19.11) | 790 | 58 |
| e_gaez_ctrl | oats | suit_corn | +2.95 (0.72) | 790 | 58 |
| e_gaez_ctrl | oats | suit_oats | -1.13 (0.46) | 790 | 58 |

### decade log gradients (coef x100, SE) [N; towns], a_lin

buy:west_nc

| product   | 1870                     | 1880                     | 1890                      | 1900                       | 1910                       |
|:----------|:-------------------------|:-------------------------|:--------------------------|:---------------------------|:---------------------------|
| butter    | +1.67 (1.41) [559; 41]   | -1.85 (1.43) [905; 65]   | -3.99 (1.28) [1,613; 97]  | -2.80 (1.79) [2,470; 113]  | -2.37 (1.24) [2,255; 102]  |
| corn      | -2.02 (2.49) [1,464; 54] | -7.17 (1.80) [1,663; 71] | -5.00 (3.61) [2,180; 113] | -2.22 (1.50) [3,279; 130]  | -1.65 (0.78) [2,816; 104]  |
| eggs      | +0.18 (1.73) [547; 42]   | +0.79 (1.00) [886; 62]   | -1.54 (0.68) [1,603; 93]  | -1.71 (0.58) [2,482; 109]  | -1.73 (0.92) [2,470; 103]  |
| export    | -1.44 (1.45) [5,969; 60] | -3.70 (1.00) [7,143; 87] | -3.24 (1.75) [9,172; 139] | -1.22 (0.80) [13,357; 150] | -1.32 (0.49) [10,805; 124] |
| hogs_live | -2.06 (0.43) [862; 36]   | -1.58 (0.56) [1,276; 66] | -1.75 (0.51) [1,717; 102] | -1.21 (0.79) [2,719; 112]  | -1.10 (0.42) [2,222; 103]  |
| local     | +1.14 (1.34) [1,535; 45] | +1.18 (1.51) [2,630; 67] | -0.14 (0.95) [4,357; 103] | -1.07 (0.74) [6,124; 116]  | -1.98 (0.92) [5,256; 107]  |
| wheat     | -0.72 (1.79) [1,558; 58] | -4.57 (0.62) [1,584; 82] | -3.85 (0.72) [1,915; 127] | -2.39 (0.62) [2,805; 131]  | -1.76 (0.53) [2,540; 104]  |

buy:east_nc

| product   | 1870                     | 1880                     | 1890                     | 1900                     | 1910                     |
|:----------|:-------------------------|:-------------------------|:-------------------------|:-------------------------|:-------------------------|
| butter    | +4.01 (2.39) [823; 28]   | -2.43 (3.00) [571; 23]   | -2.59 (6.35) [704; 17]   | +2.86 (6.15) [835; 22]   | -1.15 (3.68) [1,167; 23] |
| corn      | +8.35 (2.62) [1,618; 36] | -0.24 (7.59) [923; 27]   | +11.20 (7.16) [832; 20]  | +4.44 (4.42) [925; 22]   | +2.01 (9.66) [885; 24]   |
| eggs      | +2.23 (2.60) [896; 28]   | -0.58 (2.95) [651; 22]   | -0.85 (3.06) [706; 17]   | +5.07 (2.60) [835; 21]   | +2.36 (1.89) [1,174; 23] |
| export    | +3.36 (1.46) [5,543; 37] | +0.09 (2.86) [3,510; 30] | +4.50 (2.63) [3,127; 22] | +1.36 (2.02) [3,672; 23] | +1.69 (3.27) [4,441; 27] |
| hogs_live | -5.36 (3.25) [515; 22]   | -6.24 (1.68) [354; 19]   | -0.62 (0.78) [203; 10]   | -0.49 (0.96) [431; 17]   | -1.32 (3.99) [761; 20]   |
| local     | +2.45 (1.69) [2,535; 29] | -1.01 (2.26) [1,782; 24] | +1.36 (3.69) [2,111; 18] | +6.74 (2.79) [2,430; 22] | +1.76 (1.79) [3,010; 24] |
| wheat     | +3.30 (0.82) [1,598; 35] | +0.84 (1.14) [1,001; 24] | +0.52 (0.66) [857; 20]   | +0.89 (0.92) [913; 22]   | +1.82 (1.62) [1,138; 25] |

buy:all_us

| product   | 1870                       | 1880                       | 1890                       | 1900                       | 1910                       |
|:----------|:---------------------------|:---------------------------|:---------------------------|:---------------------------|:---------------------------|
| butter    | +5.30 (0.61) [1,798; 135]  | +1.66 (0.64) [1,841; 148]  | -0.79 (0.76) [2,509; 191]  | -1.40 (0.67) [3,754; 279]  | -2.00 (0.92) [3,952; 271]  |
| corn      | +7.68 (0.62) [4,809; 232]  | +3.89 (0.92) [3,656; 232]  | -0.10 (1.48) [3,414; 260]  | -1.16 (0.89) [4,760; 323]  | +0.34 (1.00) [4,294; 287]  |
| eggs      | +3.40 (0.79) [1,864; 136]  | +1.43 (0.64) [1,945; 144]  | -1.06 (0.72) [2,514; 192]  | -1.63 (0.51) [3,804; 288]  | -2.10 (0.89) [4,308; 297]  |
| export    | +5.61 (0.54) [16,200; 253] | +2.13 (0.66) [13,742; 279] | -0.35 (0.60) [13,678; 330] | -0.91 (0.40) [18,943; 394] | -0.50 (0.30) [17,458; 363] |
| hogs_live | +5.11 (1.24) [1,594; 80]   | -0.16 (1.06) [1,733; 112]  | -0.26 (0.37) [2,092; 157]  | -0.60 (0.31) [3,477; 237]  | -0.46 (0.29) [3,417; 240]  |
| local     | +3.97 (0.54) [5,242; 146]  | +1.77 (0.53) [5,473; 157]  | -0.10 (0.49) [6,988; 206]  | -0.54 (0.41) [9,672; 304]  | -1.40 (0.69) [9,596; 315]  |
| wheat     | +2.73 (0.59) [4,376; 198]  | +0.17 (0.77) [3,421; 211]  | -1.12 (0.49) [3,090; 252]  | -2.17 (0.40) [4,127; 287]  | -1.55 (0.23) [4,160; 263]  |

sell:west_nc

| product   | 1870                   | 1880                   | 1890                   | 1900                   | 1910                   |
|:----------|:-----------------------|:-----------------------|:-----------------------|:-----------------------|:-----------------------|
| butter    | +2.19 (2.20) [246; 20] | +0.31 (2.21) [125; 19] | nan                    | -7.19 (2.53) [90; 18]  | -2.73 (1.82) [187; 38] |
| corn      | -9.91 (4.38) [107; 15] | -1.80 (3.72) [159; 16] | +1.26 (2.99) [26; 12]  | -1.39 (0.97) [52; 11]  | -4.81 (1.59) [99; 14]  |
| eggs      | +1.73 (2.20) [201; 20] | +3.78 (2.06) [96; 15]  | nan                    | -4.92 (1.29) [64; 15]  | -3.55 (1.04) [168; 28] |
| export    | -4.36 (2.99) [199; 20] | -1.86 (3.36) [202; 20] | +0.67 (2.86) [32; 20]  | -1.62 (0.51) [111; 22] | -2.30 (1.35) [134; 22] |
| local     | +3.86 (1.64) [605; 23] | +4.81 (1.28) [275; 19] | -12.17 (2.77) [12; 12] | -4.00 (1.31) [238; 27] | -3.22 (0.98) [540; 45] |
| wheat     | -0.09 (3.22) [36; 13]  | nan                    | nan                    | -2.68 (9.36) [6; 8]    | nan                    |

sell:all_us

| product   | 1870                      | 1880                     | 1890                   | 1900                     | 1910                     |
|:----------|:--------------------------|:-------------------------|:-----------------------|:-------------------------|:-------------------------|
| butter    | +4.22 (0.71) [1,222; 95]  | +1.46 (0.55) [659; 75]   | +1.91 (1.08) [170; 52] | +1.42 (0.62) [412; 61]   | -0.17 (0.76) [431; 65]   |
| corn      | +6.09 (1.51) [796; 78]    | +5.02 (0.78) [518; 64]   | +0.67 (1.22) [88; 35]  | +2.52 (1.07) [265; 43]   | +1.35 (0.93) [227; 44]   |
| eggs      | +4.34 (1.11) [1,074; 82]  | +1.75 (0.86) [551; 67]   | +1.98 (0.76) [148; 49] | +1.30 (0.53) [391; 57]   | +0.28 (0.61) [421; 59]   |
| export    | +4.55 (0.86) [1,887; 97]  | +4.24 (0.78) [1,021; 79] | +0.25 (0.83) [167; 52] | +1.55 (0.56) [650; 68]   | +1.41 (0.69) [352; 64]   |
| hogs_live | nan                       | +0.65 (2.26) [23; 11]    | nan                    | nan                      | nan                      |
| local     | +3.51 (0.66) [3,346; 108] | +2.16 (0.52) [1,699; 86] | +0.88 (0.54) [410; 66] | +1.68 (0.34) [1,153; 80] | +0.12 (0.41) [1,216; 87] |
| wheat     | +1.49 (1.16) [425; 55]    | +3.21 (2.07) [141; 35]   | -0.18 (2.23) [18; 23]  | +0.33 (0.86) [102; 26]   | +4.58 (3.40) [22; 25]    |

### dollar gap -> cents per ton-mile (raw coefficients)
| spec | sample | product | term | coef (SE) | N | towns |
|---|---|---|---|---|---|---|
| f_dollar_gap | buy:west_nc | wheat | r_chi | -0.0169 (0.0048) | 10,402 | 218 |
| f_dollar_gap_dec1870 | buy:west_nc | wheat | r_chi | +0.0010 (0.0184) | 1,558 | 58 |
| f_dollar_gap_dec1880 | buy:west_nc | wheat | r_chi | -0.0318 (0.0043) | 1,584 | 82 |
| f_dollar_gap_dec1890 | buy:west_nc | wheat | r_chi | -0.0219 (0.0044) | 1,915 | 127 |
| f_dollar_gap_dec1900 | buy:west_nc | wheat | r_chi | -0.0149 (0.0043) | 2,805 | 131 |
| f_dollar_gap_dec1910 | buy:west_nc | wheat | r_chi | -0.0168 (0.0070) | 2,540 | 104 |
| f_dollar_gap | buy:west_nc | corn | r_chi | -0.0101 (0.0052) | 11,402 | 205 |
| f_dollar_gap_dec1870 | buy:west_nc | corn | r_chi | +0.0038 (0.0107) | 1,464 | 54 |
| f_dollar_gap_dec1880 | buy:west_nc | corn | r_chi | -0.0225 (0.0066) | 1,663 | 71 |
| f_dollar_gap_dec1890 | buy:west_nc | corn | r_chi | -0.0141 (0.0125) | 2,180 | 113 |
| f_dollar_gap_dec1900 | buy:west_nc | corn | r_chi | -0.0094 (0.0066) | 3,279 | 130 |
| f_dollar_gap_dec1910 | buy:west_nc | corn | r_chi | -0.0063 (0.0069) | 2,816 | 104 |
| f_dollar_gap | buy:west_nc | oats | r_chi | -0.0022 (0.0044) | 7,684 | 185 |
| f_dollar_gap_dec1890 | buy:west_nc | oats | r_chi | -0.0044 (0.0065) | 1,988 | 119 |
| f_dollar_gap_dec1900 | buy:west_nc | oats | r_chi | -0.0000 (0.0051) | 3,028 | 130 |
| f_dollar_gap_dec1910 | buy:west_nc | oats | r_chi | -0.0035 (0.0032) | 2,668 | 103 |
| f_dollar_gap | buy:west_nc | hogs_live | r_chi | -0.0800 (0.0276) | 8,796 | 185 |
| f_dollar_gap_dec1870 | buy:west_nc | hogs_live | r_chi | -0.0705 (0.0186) | 862 | 36 |
| f_dollar_gap_dec1880 | buy:west_nc | hogs_live | r_chi | -0.0699 (0.0228) | 1,276 | 66 |
| f_dollar_gap_dec1890 | buy:west_nc | hogs_live | r_chi | -0.0692 (0.0244) | 1,717 | 102 |
| f_dollar_gap_dec1900 | buy:west_nc | hogs_live | r_chi | -0.0894 (0.0655) | 2,719 | 112 |
| f_dollar_gap_dec1910 | buy:west_nc | hogs_live | r_chi | -0.0861 (0.0331) | 2,222 | 103 |
| f_dollar_gap | buy:west_nc | cattle | r_chi | -0.0234 (0.0292) | 5,162 | 151 |
| f_dollar_gap_dec1870 | buy:west_nc | cattle | r_chi | -0.0818 (0.0501) | 673 | 31 |
| f_dollar_gap_dec1880 | buy:west_nc | cattle | r_chi | -0.0338 (0.0416) | 1,032 | 57 |
| f_dollar_gap_dec1890 | buy:west_nc | cattle | r_chi | -0.0651 (0.0453) | 1,372 | 92 |
| f_dollar_gap_dec1900 | buy:west_nc | cattle | r_chi | +0.0084 (0.0345) | 1,526 | 78 |
| f_dollar_gap_dec1910 | buy:west_nc | cattle | r_chi | +0.0368 (0.0760) | 559 | 62 |
| f_dollar_gap | buy:east_nc | wheat | r_chi | +0.0237 (0.0067) | 5,507 | 65 |
| f_dollar_gap_dec1870 | buy:east_nc | wheat | r_chi | +0.0417 (0.0101) | 1,598 | 35 |
| f_dollar_gap_dec1880 | buy:east_nc | wheat | r_chi | +0.0066 (0.0116) | 1,001 | 24 |
| f_dollar_gap_dec1890 | buy:east_nc | wheat | r_chi | +0.0042 (0.0046) | 857 | 20 |
| f_dollar_gap_dec1900 | buy:east_nc | wheat | r_chi | +0.0081 (0.0058) | 913 | 22 |
| f_dollar_gap_dec1910 | buy:east_nc | wheat | r_chi | +0.0173 (0.0198) | 1,138 | 25 |
| f_dollar_gap | buy:east_nc | corn | r_chi | +0.0265 (0.0115) | 5,183 | 67 |
| f_dollar_gap_dec1870 | buy:east_nc | corn | r_chi | +0.0375 (0.0142) | 1,618 | 36 |
| f_dollar_gap_dec1880 | buy:east_nc | corn | r_chi | +0.0210 (0.0284) | 923 | 27 |
| f_dollar_gap_dec1890 | buy:east_nc | corn | r_chi | +0.0372 (0.0249) | 832 | 20 |
| f_dollar_gap_dec1900 | buy:east_nc | corn | r_chi | +0.0214 (0.0242) | 925 | 22 |
| f_dollar_gap_dec1910 | buy:east_nc | corn | r_chi | -0.0428 (0.0815) | 885 | 24 |
| f_dollar_gap | buy:east_nc | oats | r_chi | +0.0158 (0.0069) | 2,886 | 36 |
| f_dollar_gap_dec1890 | buy:east_nc | oats | r_chi | -0.0015 (0.0048) | 830 | 19 |
| f_dollar_gap_dec1900 | buy:east_nc | oats | r_chi | +0.0225 (0.0076) | 907 | 21 |
| f_dollar_gap_dec1910 | buy:east_nc | oats | r_chi | +0.0257 (0.0161) | 1,149 | 24 |
| f_dollar_gap | buy:east_nc | hogs_live | r_chi | -0.1923 (0.1084) | 2,264 | 51 |
| f_dollar_gap_dec1870 | buy:east_nc | hogs_live | r_chi | -0.2607 (0.1582) | 515 | 22 |
| f_dollar_gap_dec1880 | buy:east_nc | hogs_live | r_chi | -0.3163 (0.0786) | 354 | 19 |
| f_dollar_gap_dec1890 | buy:east_nc | hogs_live | r_chi | -0.0259 (0.0289) | 203 | 10 |
| f_dollar_gap_dec1900 | buy:east_nc | hogs_live | r_chi | -0.0453 (0.0549) | 431 | 17 |
| f_dollar_gap_dec1910 | buy:east_nc | hogs_live | r_chi | +0.0094 (0.3978) | 761 | 20 |
| f_dollar_gap | buy:east_nc | cattle | r_chi | -0.1273 (0.1077) | 1,841 | 47 |
| f_dollar_gap_dec1870 | buy:east_nc | cattle | r_chi | -0.1925 (0.1300) | 238 | 15 |
| f_dollar_gap_dec1880 | buy:east_nc | cattle | r_chi | -0.1933 (0.0700) | 194 | 14 |
| f_dollar_gap_dec1890 | buy:east_nc | cattle | r_chi | +0.3020 (0.2545) | 405 | 15 |
| f_dollar_gap_dec1900 | buy:east_nc | cattle | r_chi | -0.3904 (0.1891) | 496 | 17 |
| f_dollar_gap_dec1910 | buy:east_nc | cattle | r_chi | -0.3155 (0.3555) | 508 | 19 |
| f_dollar_gap | buy:all_us | wheat | r_chi | +0.0011 (0.0034) | 19,174 | 660 |
| f_dollar_gap_dec1870 | buy:all_us | wheat | r_chi | +0.0343 (0.0062) | 4,376 | 198 |
| f_dollar_gap_dec1880 | buy:all_us | wheat | r_chi | +0.0062 (0.0065) | 3,421 | 211 |
| f_dollar_gap_dec1890 | buy:all_us | wheat | r_chi | -0.0048 (0.0034) | 3,090 | 252 |
| f_dollar_gap_dec1900 | buy:all_us | wheat | r_chi | -0.0146 (0.0030) | 4,127 | 287 |
| f_dollar_gap_dec1910 | buy:all_us | wheat | r_chi | -0.0176 (0.0026) | 4,160 | 263 |
| f_dollar_gap | buy:all_us | corn | r_chi | +0.0209 (0.0035) | 20,933 | 745 |
| f_dollar_gap_dec1870 | buy:all_us | corn | r_chi | +0.0470 (0.0033) | 4,809 | 232 |
| f_dollar_gap_dec1880 | buy:all_us | corn | r_chi | +0.0242 (0.0040) | 3,656 | 232 |
| f_dollar_gap_dec1890 | buy:all_us | corn | r_chi | +0.0053 (0.0053) | 3,414 | 260 |
| f_dollar_gap_dec1900 | buy:all_us | corn | r_chi | -0.0039 (0.0043) | 4,760 | 323 |
| f_dollar_gap_dec1910 | buy:all_us | corn | r_chi | -0.0003 (0.0093) | 4,294 | 287 |
| f_dollar_gap | buy:all_us | oats | r_chi | +0.0019 (0.0015) | 11,751 | 501 |
| f_dollar_gap_dec1890 | buy:all_us | oats | r_chi | +0.0028 (0.0024) | 3,181 | 248 |
| f_dollar_gap_dec1900 | buy:all_us | oats | r_chi | +0.0025 (0.0020) | 4,349 | 299 |
| f_dollar_gap_dec1910 | buy:all_us | oats | r_chi | +0.0004 (0.0018) | 4,221 | 251 |
| f_dollar_gap | buy:all_us | hogs_live | r_chi | +0.0400 (0.0409) | 12,313 | 462 |
| f_dollar_gap_dec1870 | buy:all_us | hogs_live | r_chi | +0.3291 (0.0711) | 1,594 | 80 |
| f_dollar_gap_dec1880 | buy:all_us | hogs_live | r_chi | +0.0117 (0.0550) | 1,733 | 112 |
| f_dollar_gap_dec1890 | buy:all_us | hogs_live | r_chi | -0.0042 (0.0154) | 2,092 | 157 |
| f_dollar_gap_dec1900 | buy:all_us | hogs_live | r_chi | -0.0343 (0.0246) | 3,477 | 237 |
| f_dollar_gap_dec1910 | buy:all_us | hogs_live | r_chi | -0.0347 (0.0259) | 3,417 | 240 |
| f_dollar_gap | buy:all_us | cattle | r_chi | -0.0102 (0.0160) | 7,864 | 375 |
| f_dollar_gap_dec1870 | buy:all_us | cattle | r_chi | +0.0019 (0.0496) | 1,028 | 67 |
| f_dollar_gap_dec1880 | buy:all_us | cattle | r_chi | +0.0214 (0.0471) | 1,339 | 100 |
| f_dollar_gap_dec1890 | buy:all_us | cattle | r_chi | -0.0216 (0.0216) | 1,901 | 152 |
| f_dollar_gap_dec1900 | buy:all_us | cattle | r_chi | -0.0269 (0.0195) | 2,230 | 180 |
| f_dollar_gap_dec1910 | buy:all_us | cattle | r_chi | +0.0018 (0.0332) | 1,366 | 154 |
| f_dollar_gap | sell:west_nc | wheat | r_chi | -0.0449 (0.0405) | 58 | 36 |
| f_dollar_gap_dec1870 | sell:west_nc | wheat | r_chi | -0.0277 (0.0405) | 36 | 13 |
| f_dollar_gap_dec1900 | sell:west_nc | wheat | r_chi | +0.0129 (0.1223) | 6 | 8 |
| f_dollar_gap | sell:west_nc | corn | r_chi | -0.0246 (0.0092) | 443 | 48 |
| f_dollar_gap_dec1870 | sell:west_nc | corn | r_chi | -0.0315 (0.0165) | 107 | 15 |
| f_dollar_gap_dec1880 | sell:west_nc | corn | r_chi | -0.0088 (0.0208) | 159 | 16 |
| f_dollar_gap_dec1890 | sell:west_nc | corn | r_chi | +0.0066 (0.0072) | 26 | 12 |
| f_dollar_gap_dec1900 | sell:west_nc | corn | r_chi | -0.0074 (0.0047) | 52 | 11 |
| f_dollar_gap_dec1910 | sell:west_nc | corn | r_chi | -0.0518 (0.0190) | 99 | 14 |
| f_dollar_gap | sell:west_nc | oats | r_chi | -0.0026 (0.0041) | 80 | 23 |
| f_dollar_gap_dec1900 | sell:west_nc | oats | r_chi | -0.0089 (0.0013) | 47 | 8 |
| f_dollar_gap_dec1910 | sell:west_nc | oats | r_chi | +0.0109 (0.0069) | 29 | 11 |
| f_dollar_gap | sell:west_nc | hogs_live | r_chi | -1.4956 (1.8559) | 16 | 27 |
| f_dollar_gap | sell:west_nc | cattle | r_chi | -0.3810 (0.0561) | 21 | 21 |
| f_dollar_gap | sell:all_us | wheat | r_chi | +0.0333 (0.0169) | 708 | 128 |
| f_dollar_gap_dec1870 | sell:all_us | wheat | r_chi | +0.0324 (0.0174) | 425 | 55 |
| f_dollar_gap_dec1880 | sell:all_us | wheat | r_chi | +0.0443 (0.0372) | 141 | 35 |
| f_dollar_gap_dec1890 | sell:all_us | wheat | r_chi | +0.0020 (0.0177) | 18 | 23 |
| f_dollar_gap_dec1900 | sell:all_us | wheat | r_chi | +0.0034 (0.0101) | 102 | 26 |
| f_dollar_gap_dec1910 | sell:all_us | wheat | r_chi | +0.0920 (0.0722) | 22 | 25 |
| f_dollar_gap | sell:all_us | corn | r_chi | +0.0323 (0.0043) | 1,894 | 194 |
| f_dollar_gap_dec1870 | sell:all_us | corn | r_chi | +0.0389 (0.0077) | 796 | 78 |
| f_dollar_gap_dec1880 | sell:all_us | corn | r_chi | +0.0356 (0.0050) | 518 | 64 |
| f_dollar_gap_dec1890 | sell:all_us | corn | r_chi | +0.0029 (0.0048) | 88 | 35 |
| f_dollar_gap_dec1900 | sell:all_us | corn | r_chi | +0.0170 (0.0068) | 265 | 43 |
| f_dollar_gap_dec1910 | sell:all_us | corn | r_chi | +0.0210 (0.0120) | 227 | 44 |
| f_dollar_gap | sell:all_us | oats | r_chi | +0.0054 (0.0020) | 437 | 90 |
| f_dollar_gap_dec1890 | sell:all_us | oats | r_chi | +0.0010 (0.0040) | 61 | 31 |
| f_dollar_gap_dec1900 | sell:all_us | oats | r_chi | +0.0063 (0.0024) | 273 | 42 |
| f_dollar_gap_dec1910 | sell:all_us | oats | r_chi | +0.0068 (0.0030) | 103 | 40 |
| f_dollar_gap | sell:all_us | hogs_live | r_chi | +0.0465 (0.1186) | 39 | 53 |
| f_dollar_gap_dec1880 | sell:all_us | hogs_live | r_chi | +0.0488 (0.1257) | 23 | 11 |
| f_dollar_gap | sell:all_us | cattle | r_chi | -0.3158 (0.1431) | 33 | 40 |
| f_dollar_gap_dec1870 | sell:all_us | cattle | r_chi | -0.2290 (0.0831) | 17 | 11 |
