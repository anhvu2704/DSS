# HÆ°á»›ng dáº«n cháº¡y pipeline DSS Ã¢m nháº¡c trÃªn Colab

ToÃ n bá»™ code náº±m trong 6 notebook á»Ÿ thÆ° má»¥c `BIGDATA/colab/`. Má»—i notebook tá»± Ä‘á»c dá»¯ liá»‡u tá»« `MyDrive/BIGDATA/data_music` vÃ  lÆ°u káº¿t quáº£ vÃ o `data_music/processed/`. KhÃ´ng cáº§n upload hay import file `.py` nÃ o.

**Dá»¯ liá»‡u crawl Ä‘Ã£ Ä‘á»§, khÃ´ng cáº§n crawl láº¡i.** 14.559/14.560 video cÃ³ comment Ä‘Ã£ crawl xong; video cÃ²n thiáº¿u chá»‰ cÃ³ 3 comment.

## Thá»© tá»± cháº¡y

| # | Notebook | GPU | Thá»i gian Æ°á»›c tÃ­nh | Cáº§n cháº¡y trÆ°á»›c | Káº¿t quáº£ (`data_music/processed/â€¦`) |
|---|---|---|---|---|---|
| 1 | `01_eda_tien_xu_ly` | khÃ´ng | 5â€“25 phÃºt | â€” | `events_clean.parquet`, `items.parquet`, `spam_report.csv` |
| 2 | `02_chia_du_lieu` | khÃ´ng | 10â€“20 phÃºt | 01 | `splits/split_comparison.csv` (cÄƒn cá»© chá»n cÃ¡ch chia) |
| 3 | `03_lightgcn_cuon_chieu` | **T4** | 2â€“3 giá» (`"nhanh"`: khoáº£ng 40 phÃºt) | 01 | `lightgcn/` (káº¿t quáº£, embedding) |
| 4 | `04_ba_tang_ngu_canh_ahp` | **T4** | 30â€“60 phÃºt | 03 | `three_tier/` (káº¿t quáº£ 3 táº§ng, Î») |
| 5 | `05_lich_bien_tap_dip_le` | khÃ´ng | 5â€“10 phÃºt | 01 | `editorial/` (káº¿ hoáº¡ch theo dá»‹p lá»…) |
| 6 | `06_lineup_nghe_si` | khÃ´ng | 5â€“15 phÃºt | 01 (dÃ¹ng 03 náº¿u cÃ³) | `lineup/` (so sÃ¡nh line-up) |

Notebook 05 vÃ  06 chá»‰ cáº§n 01. CÃ³ thá»ƒ cháº¡y hai notebook nÃ y trong lÃºc chá» 03.

## CÃ¡c bÆ°á»›c cho má»—i notebook

1. Má»Ÿ Google Drive, vÃ o `BIGDATA/colab`, chuá»™t pháº£i vÃ o notebook, chá»n **Má»Ÿ báº±ng â†’ Google Colaboratory**.
2. Vá»›i notebook 03 vÃ  04, vÃ o **Runtime â†’ Change runtime type â†’ T4 GPU â†’ Save**.
3. Chá»n **Runtime â†’ Run all**. Khi Ä‘Æ°á»£c há»i quyá»n truy cáº­p Google Drive, chá»n **Cho phÃ©p**.
4. Chá» cháº¡y háº¿t. Báº£ng káº¿t quáº£ vÃ  biá»ƒu Ä‘á»“ hiá»‡n ngay dÆ°á»›i tá»«ng cell.

## Train notebook 03 trÃªn Kaggle (thay cho Colab)

DÃ¹ng `03_lightgcn_cuon_chieu_kaggle.ipynb`. Code, tham sá»‘ vÃ  seed giá»‘ng báº£n Colab. CÃ³ thá»ƒ **cháº¡y ná»n Ä‘áº¿n 12 giá»**, táº¯t trÃ¬nh duyá»‡t váº«n cháº¡y.
1. **Táº¡o dataset Ä‘áº§u vÃ o:** vÃ o Kaggle, chá»n *Datasets â†’ New Dataset*. Upload `events_clean.parquet` vÃ  `items.parquet` tá»« Drive `data_music/processed/`, Ä‘á»ƒ cháº¿ Ä‘á»™ Private.
2. **Má»Ÿ notebook:** chá»n *Code â†’ New Notebook â†’ File â†’ Import Notebook*, rá»“i chá»n file `_kaggle`.
3. **Gáº¯n dá»¯ liá»‡u vÃ  GPU:** *Add Input* chá»n dataset vá»«a táº¡o; *Settings â†’ Accelerator* chá»n **GPU T4 x2**.
4. **Cháº¡y ná»n:** chá»n *Save Version â†’ Save & Run All (Commit)*. Khi xong, vÃ o tab *Output* táº£i `lightgcn.zip`, giáº£i nÃ©n vÃ o Drive `data_music/processed/`, rá»“i cháº¡y 04 trÃªn Colab.
5. **Cháº¡y tiáº¿p pháº§n Ä‘Ã£ train dá»Ÿ trÃªn Colab:**
   - NÃ©n thÆ° má»¥c Drive `processed/lightgcn/` thÃ nh `lightgcn.zip`, rá»“i thÃªm vÃ o dataset Ä‘áº§u vÃ o.
   - Giá»¯ `CHE_DO` **giá»‘ng láº§n cháº¡y cÅ©**. Máº·c Ä‘á»‹nh báº£n Kaggle lÃ  `"nhanh"`.

## Cháº¡y notebook 04 trÃªn Kaggle

DÃ¹ng `04_ba_tang_ngu_canh_ahp_kaggle.ipynb`. Code, tham sá»‘ vÃ  seed giá»‘ng báº£n Colab.
1. Import notebook nhÆ° báº£n 03.
2. *Add Input* thÃªm 2 nguá»“n:
   - dataset chá»©a `events_clean.parquet` + `items.parquet`;
   - *Notebook Output* cá»§a notebook 03 Kaggle, hoáº·c má»™t dataset chá»©a `lightgcn.zip`.
3. Chá»n **GPU T4 x2**, rá»“i *Save & Run All (Commit)*.
4. Táº£i `three_tier.zip` á»Ÿ tab *Output*. Giáº£i nÃ©n vÃ o thÆ° má»¥c Drive **`data_music/processed/`**, vÃ¬ trong zip Ä‘Ã£ cÃ³ sáºµn thÆ° má»¥c `three_tier/`.
5. **Cháº¡y tiáº¿p náº¿u bá»‹ ngáº¯t:** *Add Input â†’ Notebook Output* chá»n version trÆ°á»›c cá»§a chÃ­nh notebook nÃ y.

**Khi giáº£i nÃ©n báº±ng Windows**, *Extract All* tá»± thÃªm thÆ° má»¥c con trÃ¹ng tÃªn. HÃ£y xÃ³a pháº§n Ä‘uÃ´i Ä‘Æ°á»ng dáº«n Ä‘á»ƒ Ä‘Ã­ch chá»‰ cÃ²n `...\processed`.

## Notebook 04b: mÃ´ hÃ¬nh ngá»¯ cáº£nh cÃ¡ nhÃ¢n (Kaggle)

DÃ¹ng `04b_mo_hinh_ngu_canh_ca_nhan_kaggle.ipynb`.
1. *Add Input* thÃªm **3 nguá»“n**: dataset `events_clean` vÃ  `items`; Output cá»§a notebook **03**; Output cá»§a notebook **04**.
2. Chá»n **GPU T4 x2**, rá»“i *Save & Run All (Commit)*. Thá»i gian cháº¡y khoáº£ng 40â€“70 phÃºt.
3. Táº£i `three_tier_ltr.zip`, giáº£i nÃ©n vÃ o thÆ° má»¥c **`processed/`**.
4. Khá»Ÿi Ä‘á»™ng láº¡i web (`demo/web_dss/chay_web.bat`). Chiáº¿n lÆ°á»£c "ðŸ§  Ngá»¯ cáº£nh cÃ¡ nhÃ¢n (AI)" sáº½ tá»± báº­t.

## Cáº§n kiá»ƒm tra sau má»—i notebook

| Notebook | Kiá»ƒm tra |
|---|---|
| 01 | DÃ²ng cuá»‘i in `âœ… KIá»‚M TRA: giá»¯ láº¡i ~97â€“98% comment`. Náº¿u chá»‰ khoáº£ng 75% lÃ  Ä‘ang má»Ÿ báº£n cÅ©: Ä‘Ã³ng tab vÃ  má»Ÿ láº¡i file trong `colab/`. |
| 02 | Báº£ng má»¥c 5â€“7 cÃ³ Ä‘á»§ 7 cÃ¡ch chia; cá»™t "Recall tÄƒng do rÃ² rá»‰" cá»§a `C_cuon_chieu` xáº¥p xá»‰ 0. |
| 03 | Má»¥c 5 in `âœ… LightGCN thÆ°á»ng: â€¦ epoch | LightGCN Ä‘á»™ng: half_life = â€¦ ngÃ y`; má»¥c 7 cÃ³ báº£ng tá»•ng há»£p vÃ  dÃ²ng "ChÃªnh lá»‡ch ghÃ©p cáº·p". |
| 04 | Báº£ng AHP cÃ³ CR < 0,1 (âœ…); má»¥c 4 in `âœ… Î»* = â€¦`; má»¥c 6 cÃ³ vÃ­ dá»¥ gá»£i Ã½ kÃ¨m cá»™t "lÃ½ do". |
| 05 | CÃ³ báº£n Ä‘á»“ nhiá»‡t lift vÃ  báº£ng "kiá»ƒm chá»©ng nÄƒm sau". |
| 06 | Báº£ng so sÃ¡nh line-up cÃ³ cá»™t "Tá»‘i Æ°u (ILP)" vÃ  tá»‰ lá»‡ "tham lam / tá»‘i Æ°u". |

## Náº¿u Colab bá»‹ ngáº¯t giá»¯a chá»«ng

- **Notebook 03 vÃ  04:** káº¿t quáº£ Ä‘Æ°á»£c lÆ°u sau má»—i láº§n train hoáº·c má»—i thÃ¡ng. Cháº¡y láº¡i **Run all**, cÃ¡c pháº§n Ä‘Ã£ xong sáº½ tá»± bá» qua.
- **Notebook 01:** dá»¯ liá»‡u thÃ´ Ä‘Ã£ cÃ³ cache (`raw_*.parquet`), nÃªn láº§n cháº¡y sau nhanh. Chá»‰ Ä‘áº·t `REBUILD_CACHE = True` khi crawl thÃªm dá»¯ liá»‡u má»›i.
- **Háº¿t lÆ°á»£t GPU miá»…n phÃ­:** á»Ÿ notebook 03, Ä‘áº·t `CHE_DO = "nhanh"`. Cháº¿ Ä‘á»™ nÃ y chá»‰nh tham sá»‘ trÃªn 2 thÃ¡ng vÃ  bÃ¡o cÃ¡o trÃªn 3 thÃ¡ng (08â€“10/2026).
- **Muá»‘n cháº¡y láº¡i 03 tá»« Ä‘áº§u**, vÃ­ dá»¥ sau khi Ä‘á»•i tham sá»‘: xÃ³a thÆ° má»¥c `data_music/processed/lightgcn/`. Sau Ä‘Ã³ cÅ©ng xÃ³a `three_tier/` Ä‘á»ƒ cháº¡y láº¡i 04.

## Tham sá»‘ cÃ³ thá»ƒ chá»‰nh (cell Ä‘áº§u má»—i notebook)

| Notebook | Tham sá»‘ | Máº·c Ä‘á»‹nh |
|---|---|---|
| 01 | `BURST_N`, `DEG_MAX`, `SELF_DUP_*`, `GLOBAL_DUP_*` (luáº­t lá»c spam) | 10 video/10 phÃºt, 150 video |
| 03 | `CHE_DO`, `HALF_LIFES`, `EMB`, `LAYERS`, `PL_BOOST`, `BULK_W` | `"day_du"`, [None, 60, 180], 64, 3, 1,5, 0,5 |
| 04 | Ma tráº­n AHP `AHP_INPUT`, `CAP` (sá»‘ bÃ i tá»‘i Ä‘a má»—i nghá»‡ sÄ©), `LAMBDAS` | xem notebook, 3, [0â€¦4] |
| 05 | `HOLIDAYS` (ngÃ y lá»… theo tá»«ng nÄƒm), `MIN_N`, `BASE_DAYS` | 8 lÆ°á»£t, 28 ngÃ y |
| 06 | `MIN_SONGS`, `LOOKBACK`, `COST_OVERRIDE` (cÃ¡t-xÃª tháº­t náº¿u cÃ³) | 2 bÃ i, 365 ngÃ y, `{}` |

## Gá»­i láº¡i káº¿t quáº£ Ä‘á»ƒ phÃ¢n tÃ­ch tiáº¿p

Sau khi cháº¡y xong, gá»­i:
- Báº£ng má»¥c 7 cá»§a notebook 02.
- Báº£ng tá»•ng há»£p vÃ  cÃ¡c dÃ²ng "chÃªnh lá»‡ch ghÃ©p cáº·p" cá»§a notebook 03 vÃ  04.
- Báº£ng "kiá»ƒm chá»©ng nÄƒm sau" cá»§a notebook 05.
- Báº£ng so sÃ¡nh line-up vÃ  pháº§n kiá»ƒm chá»©ng há»£p tÃ¡c cá»§a notebook 06.

Náº¿u cÃ³ lá»—i, chá»¥p hoáº·c dÃ¡n **toÃ n bá»™ thÃ´ng bÃ¡o lá»—i** (tá»« dÃ²ng `Traceback` trá»Ÿ xuá»‘ng) kÃ¨m tÃªn cell.


