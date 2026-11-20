# 🎬 VIRALO YouTube Proxy Server
# Run this cell to start the YouTube download proxy.
# Then copy the ngrok URL and set it on Vercel.

# Step 1: Install
!pip install -q flask pyngrok yt-dlp

# Step 2: Your ngrok token (get FREE at https://dashboard.ngrok.com/signup)
NGROK_AUTH_TOKEN = "3MMK8ePhIznGCkqSTCKG8Dxhr07_7Rr2nJJ9qViMpDBsjqSWd"

# Step 3: YouTube cookies (pre-filled from your browser)
YOUTUBE_COOKIES = '''# Netscape HTTP Cookie File\n.youtube.com	TRUE	/	TRUE	1822740557	LOGIN_INFO	AFmmF2swRQIgSZj0koPJ2LCaOCricR2WIrmyimX8n1wJQaUiEPImVZACIQDoyEV6fHc8nwEQmlHK9P0jTBSft8M3qx6XTbdmp15Pwg:QUQ3MjNmeWxqaGx6SFNXbzAtcWlPeTJiTDdmckdtcnQ4RVVXSWR2TUZ4b3U0UGZraEhwYmx2c2dzNzBTdHRqckpMYk1jc3pCY3BDVzVOQzE5TmFGQnNlR3lUa3h4dGFZZ1h3Y3N6UDNWMF9JTHVDUndkZnlDc1BtZHZUbzlmWUdGQnNLcTdaV1JqX0JpRG1qbkZ0b0xBS1p1SUEzdllkaGF3\n.youtube.com	TRUE	/	TRUE	1806404220	__Secure-BUCKET	CI4D\n.youtube.com	TRUE	/	FALSE	1829131009	SID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1tIBsg5AGfolTQ4_kaPzKUGwACgYKARwSARISFQHGX2MiVNh1nd5rprU5wW_8WtiI9xoVAUF8yKrZudsMLooFhC0azJtdMRou0076\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-1PSID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1t_YnvNVZ1iLY6lX4bUrUVTQACgYKASoSARISFQHGX2MiTKPxIwd3c8Y0Hnw4aMjUPxoVAUF8yKqbCUBy5fi8PiSyYGIJISWM0076\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-3PSID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1tNQkuCPg8o_vwtQYoglCuzAACgYKAaQSARISFQHGX2MiCcAWR75bP5_S0vnFfQsnqhoVAUF8yKrNDu7sFLSt7-Q5RalMHHin0076\n.youtube.com	TRUE	/	FALSE	1829131009	HSID	AriBayXnQGnv-JP5t\n.youtube.com	TRUE	/	TRUE	1829131009	SSID	Ap2bALxw4lslftIpI\n.youtube.com	TRUE	/	FALSE	1829131009	APISID	1mymKHko51OBxTJC/AJ5T4YTrEXKP4mSTY\n.youtube.com	TRUE	/	TRUE	1829131009	SAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-1PAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-3PAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829711330	PREF	f4=4010000&f6=40000000&tz=Asia.Calcutta&f7=100\n.youtube.com	TRUE	/	TRUE	1826687052	__Secure-1PSIDTS	sidts-CjUBnJZzahcr42R4x_7Zj4GJv-W9dgr89arv9mpRWv9Yp-s6u5sX6e4cEO8MBiYrLn42XR0C-hAA\n.youtube.com	TRUE	/	TRUE	1826687052	__Secure-3PSIDTS	sidts-CjUBnJZzahcr42R4x_7Zj4GJv-W9dgr89arv9mpRWv9Yp-s6u5sX6e4cEO8MBiYrLn42XR0C-hAA\n.youtube.com	TRUE	/	FALSE	1826687336	SIDCC	APD_SKED07G1zxti3ZjXip90qkkwMBVXYmHixSY726m5Xh6KRLJAf1DYxbisD86ESaDVnGoZPg\n.youtube.com	TRUE	/	TRUE	1826687336	__Secure-1PSIDCC	APD_SKGaBYsQw4WC7n859CZkaTB-mp78nB6snj2tRoOmenDptnD91RULajiEcU1FcuoOgrqAkQ\n.youtube.com	TRUE	/	TRUE	1826687336	__Secure-3PSIDCC	APD_SKGusnzEIgeQkqZ0I9t8Cm7NGcvA4kQyH7dFo2-vAObtvVSs3nDX614MKT2zly5hF9YZ2g\n.youtube.com	TRUE	/	TRUE	0	YSC	TSHVaoRKOZ8\n.youtube.com	TRUE	/	TRUE	1810703325	VISITOR_INFO1_LIVE	dywR6CeTGGE\n.youtube.com	TRUE	/	TRUE	1810703325	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgGw%3D%3D\n.youtube.com	TRUE	/	TRUE	1822740557	LOGIN_INFO	AFmmF2swRQIgSZj0koPJ2LCaOCricR2WIrmyimX8n1wJQaUiEPImVZACIQDoyEV6fHc8nwEQmlHK9P0jTBSft8M3qx6XTbdmp15Pwg:QUQ3MjNmeWxqaGx6SFNXbzAtcWlPeTJiTDdmckdtcnQ4RVVXSWR2TUZ4b3U0UGZraEhwYmx2c2dzNzBTdHRqckpMYk1jc3pCY3BDVzVOQzE5TmFGQnNlR3lUa3h4dGFZZ1h3Y3N6UDNWMF9JTHVDUndkZnlDc1BtZHZUbzlmWUdGQnNLcTdaV1JqX0JpRG1qbkZ0b0xBS1p1SUEzdllkaGF3\n.youtube.com	TRUE	/	TRUE	1810702188	VISITOR_INFO1_LIVE	CC3fWBYkdwg\n.youtube.com	TRUE	/	TRUE	1810702188	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgQQ%3D%3D\n.youtube.com	TRUE	/	TRUE	1804090911	VISITOR_INFO1_LIVE	ATxAOJwg68E\n.youtube.com	TRUE	/	TRUE	1804090911	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgLQ%3D%3D\n.youtube.com	TRUE	/	TRUE	1804090910	__Secure-YNID	21.YT=IeAbhNwxyBcA2noHQGvDSXkL1vmJ3PNfvJdOdb1ZyPZOuux6vf5MY8Lz3IfafIw9RJDSgHldO6fCSSKv9lEbCVZyPAfvSpryX1G_QLMZmc3O7VlpmQEKOLOOexWPNqlCqD7Bl0KRr2NXHba6GdkLneI2bbufgPniPH77-TuUC0WrnrbIZ2lFUZPyARpfgbto25acNT_GEB-e_usJI7BkwFFXqePv7KPXP4RVwaWX8Ab1FEiOsPsUqoNxXMjUT6N4-lAq09xA0PAoj3wd7gQ7w3wFKnDPzXGYRlet76Rp4sI3ru7AYAOzGA_50-zttDwcQXzrFN3Kmk95pVWDNAxniw\n.youtube.com	TRUE	/	TRUE	1804090911	__Secure-ROLLOUT_TOKEN	CMbtsdzG0q3b5QEQxZTh0qrVlgMY35_G06rVlgM%3D\n.youtube.com	TRUE	/	TRUE	1804566982	VISITOR_INFO1_LIVE	wbTxe2XMqDQ\n.youtube.com	TRUE	/	TRUE	1804566982	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgXw%3D%3D\n.youtube.com	TRUE	/	TRUE	1804566972	__Secure-YNID	21.YT=bRxmvAAkVH-O1ApxoFpAIiCnEM23oeCnp6wn7GFiuyKlKIgEODui_PnUwl8KuS1AoALjjTb883de9u05X5ayhjNvMEz3tY4WyFgvN1mjUQEkWHBJFZdCN5hBwkJ-fma1L7hfKnlXLCdAIpbdOzWRLxAdcYNHOLbHzfQiF8QUmTBQpG1pxyrAsNNutFNxj-RnWhkfkpn3WREIFTh9A1UIL9RE7yEUoDvKWjVAtBPaV4EwJEC2Oy_nN5kaS4lkoOvjVRawcjtx0mlXernnvDdJGkojDAW-hHJXo2O8ao4ePZ_bu-BpLgy_GmqFvWeXBmwIFweRnOERIQDi_QACTWl_Ig\n.youtube.com	TRUE	/	TRUE	1804566982	__Secure-ROLLOUT_TOKEN	CMup2oKjwJm3ZBCuh86PmOOWAxjXsKaUmOOWAw%3D%3D\n.youtube.com	TRUE	/	TRUE	1804679756	__Secure-YNID	21.YT=UkjFbGp3iA_VNrY3IgEtHE0TXbAW14f1XtHCkiBNeYxb6MLQmHpZVW-NPs2IhiYLVXq94Rxufy_ksnfR-6GKmZQYxyWWs9biXfRZ4a1mgo1sBSGyKHTsVxyzQqsealAVIUKP-AExH8QRRI2bw-gfuGQb9GR661o1RtsMH8wdEfIfCU1ToPjAmXbMEeYBsPFZSGkQrIXD5KpQm8i7yBtXWp1xK8veVaDCnCp4Z42EPIphQmZu21Wcxv86B4Pl25AW2B0fwf8K3ooEXCg90FosPszLVe71jgEOihbl6tipluyOqW73VRMgtjWokml4mzcqcuu50nbupwYm3wXQB08DKQ\n.youtube.com	TRUE	/	TRUE	1804679756	VISITOR_INFO1_LIVE	UAj2Vma4Tes\n.youtube.com	TRUE	/	TRUE	1804679756	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgEQ%3D%3D\n.youtube.com	TRUE	/	TRUE	1804679756	__Secure-ROLLOUT_TOKEN	CLi-h-2-9OCBJxDcgdujvOaWAxjcgdujvOaWAw%3D%3D\n.youtube.com	TRUE	/	TRUE	1804767051	__Secure-YNID	21.YT=MQ-I8Ujq-zTOEXe-AQF4GJ61e3GjpPzQN1o0mnnxvJUs8lqNeuyBKClCFB8-0C95_NMoiVnqFZ2Ye9iLs-2yu7_PKWma-sYkcWbmLXDhesiaGyqe2rKfTs48KQOLYGgppezFa_xXH60C7eFXK8DenALT0eNDNMMUKraxkQDHCXSUKv48GfLdUmbP8AdKqf9m84rrY9IFXeeaD_QHe-gz9qtnFAWzE-3hh9JUNm7Dri1Yck44SIsC5pKKJaOZM4hZKBPx9G8I8IsRChC_ccB2MJ4Vr-MMvz-70pbLPWy3w7nT5wY1mahArdYO8F3xuim3XmTMsXRQB4ZHuD3-Bc0lxA\n.youtube.com	TRUE	/	TRUE	1804767051	VISITOR_INFO1_LIVE	cwaynpghd-s\n.youtube.com	TRUE	/	TRUE	1804767051	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgQg%3D%3D\n.youtube.com	TRUE	/	TRUE	1804767051	__Secure-ROLLOUT_TOKEN	CMS86sKb6aCqowEQ663-u4HplgMY663-u4HplgM%3D\n.youtube.com	TRUE	/	TRUE	1805465685	VISITOR_INFO1_LIVE	pq7E_1K8xsc\n.youtube.com	TRUE	/	TRUE	1805465685	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgEg%3D%3D\n.youtube.com	TRUE	/	TRUE	1805273176	VISITOR_INFO1_LIVE	GHp8dor0Qv8\n.youtube.com	TRUE	/	TRUE	1805273176	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgHg%3D%3D\n.youtube.com	TRUE	/	TRUE	1805273175	__Secure-YNID	21.YT=XRqX3dShfBOpRqw1MQzu4e6G_niQvhgejyYS9qwJiFS-68gUD4uFAZjyPN5BtN87OH4OqsJu8o5824uE44QCEydlGY690DBd2hUjXOfktB-ru_iAjYqcgA1zfGhEzLIGnW-S31l8zeyiegGK178VoK-x8lpNu5ROwGTfrlZiiEz2JXKbrIVmjDxsW8M_eggKZx2Hu6dt9Y0lMKdCbj_qfUA8FViKjFPT8YN4ILME3GoH9hv5Sh2YPVqka4xV_diHqzalhgSVl3fJ7zPYu8JyosioCOjDrfmeLzNPRKmFqvptMCr8_nrj65QE-sM_Qy-OLBkglqRDtpDjj5QATTqblw\n.youtube.com	TRUE	/	TRUE	1805465619	__Secure-YNID	21.YT=fuujV8zvsX9bPHzKARBsd3V3Ch0ewzfmqZpLw8EGC-i4IukkAb2qySUOBF_ReQXzxfpQkRAjSkVliGnEqWJOk-dj7AaVbShnP9dMyrQz4OjECUuRhOPlUO5ENLUff4UKB9xHwnjp1p7wPgksY2KMSGkecKVoLhbIGeWOO900-m4YRdR_ynupCoKoAlnjyVbllDtJjRsy1RL18xNuR99VsHIF2_A0JvNU7tNa76sfFFHjWcoRChRUet7NUOyMFmoMrV59mC4IoYlPAkb_iOoM5CWilSaaxTL5uMvAou8Xyz5eEQ-48eWyT14CiyTnJ0vxjGwx3Qq1ZeKsHbBHwtQlRg\n.youtube.com	TRUE	/	TRUE	1805465619	__Secure-ROLLOUT_TOKEN	CJ3vhZiIhp_88QEQ0_Ppxfb1lgMYhv6H66v9lgM%3D\n.youtube.com	TRUE	/	TRUE	1806404220	__Secure-BUCKET	CI4D\n.youtube.com	TRUE	/	TRUE	1808237841	VISITOR_INFO1_LIVE	U-M6mXmW0VQ\n.youtube.com	TRUE	/	TRUE	1808237841	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgWg%3D%3D\n.youtube.com	TRUE	/	TRUE	1808237818	__Secure-YNID	CtsBCAUSjQEB8QZuZvMEH3KzNlCkQIVcFqpaSxr8muiDXf5WossGrY-c2bvqZ7cgApmhvb5TkWweqzp_t7DwgslczUXuF9OtwmP5IkZU4dKOdaAUmqqS9dY2WpYP5BX99o4p7tGfBapkoQVHLuzybcS_uMdO-jOnT3WPIFxK0ao4wbjBzrE9wrnptlkh9TSnv-_tgFgoBTJFAd6pnU8QtdMu7b-M_JrBhRvzMfWCSRCIgeWJWHGgsRrqxd61v35oQo2wYsFfZbI2VvaBeRUIKnpC1WvyVcjX42OwjAIF\n.youtube.com	TRUE	/	TRUE	1808237841	__Secure-ROLLOUT_TOKEN	CN78tsPY6pvNjQEQuLvvi4POlwMYqsbIloPOlwM%3D\n.youtube.com	TRUE	/	TRUE	1808727751	__Secure-ROLLOUT_TOKEN	CJ61gpaxsq7tRhCXttH33veWAxjU6YidpNyXAw%3D%3D\n.youtube.com	TRUE	/	TRUE	0	YSC	e8CGPiRdDtk\n.youtube.com	TRUE	/	TRUE	1809313610	__Secure-YNID	CtoBCAUSjAEBDB6PDIuqQGMlXDRKv0HQjT5gFyFAxPDcNTaCGTetXOhYns7pK5NPnO6dPDFxVGYrdl6X4jXhR6o-eF5P5Lh0uIPLEZdJsfdse0LSW9fgFCRceuLGI9SnkgpgORMFDMW28RByKScJ-X0CtwvFIrDm3a-pTAlkzjOsTpb_R9Zf4pPwuA5px2wzdy8g9SgFMkUBHFj1asOptFCDbuCUop9TtivIOzYUt68OMqHZmsy8Cx0gbf1q4qIYpDN6jPAWVo4I3Cbt3CT-dgKZpLKYaO-PUVVYyww\n.youtube.com	TRUE	/	TRUE	1809313610	VISITOR_INFO1_LIVE	QWkkOpVkZGQ\n.youtube.com	TRUE	/	TRUE	1809313610	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgTQ%3D%3D\n.youtube.com	TRUE	/	TRUE	1809313610	__Secure-ROLLOUT_TOKEN	CNbN-Z2YiqmpnQEQrNuz3artlwMYrNuz3artlwM%3D\n.youtube.com	TRUE	/	FALSE	1829131009	SID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1tIBsg5AGfolTQ4_kaPzKUGwACgYKARwSARISFQHGX2MiVNh1nd5rprU5wW_8WtiI9xoVAUF8yKrZudsMLooFhC0azJtdMRou0076\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-1PSID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1t_YnvNVZ1iLY6lX4bUrUVTQACgYKASoSARISFQHGX2MiTKPxIwd3c8Y0Hnw4aMjUPxoVAUF8yKqbCUBy5fi8PiSyYGIJISWM0076\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-3PSID	g.a000EwnAhi6k5nha12zczKQv-AqhdtYZFUhfp_qC83m5Vi-XSl1tNQkuCPg8o_vwtQYoglCuzAACgYKAaQSARISFQHGX2MiCcAWR75bP5_S0vnFfQsnqhoVAUF8yKrNDu7sFLSt7-Q5RalMHHin0076\n.youtube.com	TRUE	/	FALSE	1829131009	HSID	AriBayXnQGnv-JP5t\n.youtube.com	TRUE	/	TRUE	1829131009	SSID	Ap2bALxw4lslftIpI\n.youtube.com	TRUE	/	FALSE	1829131009	APISID	1mymKHko51OBxTJC/AJ5T4YTrEXKP4mSTY\n.youtube.com	TRUE	/	TRUE	1829131009	SAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-1PAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829131009	__Secure-3PAPISID	CF9UASzDCQ228CyM/AEFVH8dub2nvIgtwo\n.youtube.com	TRUE	/	TRUE	1829711330	PREF	f4=4010000&f6=40000000&tz=Asia.Calcutta&f7=100\n.youtube.com	TRUE	/	TRUE	1810612552	__Secure-YNID	CtsBCAUSjQEBDB6PDMeO_ujeQOSPYSKyhiAqFpNPjABlaITCwFVTvxWDkLqYqbzjtnpB6HwZzJH9ac1QYHAo_UOJl3_gQb8VljVKY_rbWQ8KKJs96IU8qrd7oREzUnvBJgbCK5vt-WSCU85ZCP6hrtSTUS7-q--56Eu26lGtW6nZs3ZBvnfqMAW4PCPGR9sRFaEJ6_woBTJFARxY9WpQL8geB2Lx5dPgeMvgEjlFztouPPWxqHe4lvguuEGjFXiBoxIAD2xQi_S3WEPza3O-UCOpZ5btX6Id6_9RZRAB\n.youtube.com	TRUE	/	TRUE	0	YSC	baLu-_XuZbo\n.youtube.com	TRUE	/	TRUE	1810612552	VISITOR_INFO1_LIVE	fYwxUSfu9Zk\n.youtube.com	TRUE	/	TRUE	1810612552	VISITOR_PRIVACY_METADATA	CgJJThIEGgAgFw%3D%3D\n.youtube.com	TRUE	/	TRUE	1810612552	__Secure-ROLLOUT_TOKEN	CISc4MWRsuDP4QEQqbSX1JGTmAMYqbSX1JGTmAM%3D\n.youtube.com	TRUE	/	TRUE	1810701365	__Secure-YNID	CuwBCAUSngEBDB6PDN4TZObhdv1qVK-QdF4hQhIN5v-Z2dO9SEtu0ZBFASuio9zKR-7k-YZltUvf1_G834w0azLB4esgYZWfnMV6h8C1jBogwxRl1wfkIrp6Xoyi-rCs5rcuTTxUQ7_9Jw-_XTY7eLq-7RReMC1OhUPh6TYWutnzGqr2YWsRHyjPVxFQuKtmtHdYgCwh6yumvviRHGu7ewn4OKhQ7SgFMkUBHFj1arAhwUCEPJui0lL5vI_fnFTl7vzdbwqkMJDtwdKYT16kIjCJdIosr5PhfHvXUy_YmVxOvoObgoZqEMLK8LKfPQw\n.youtube.com	TRUE	/	TRUE	1810701365	__Secure-ROLLOUT_TOKEN	CPWSu5nYy-XpcxDH6ZLX88qWAxj6oYXC3JWYAw%3D%3D\n.youtube.com	TRUE	/	TRUE	1810702187	__Secure-YNID	CuwBCAUSngEBDB6PDBSu3yKa0FKH9EyaFpQaL_rz2I1h20APVefX1qg2yEVdDwMSkbkSMlmszFT-MPftOm_OeAf8AiL494HuDTWolFmmCCN2zcRzbKpz1wvPD1gOICwaz0jJM9pZgO6Cwnlh2dAJZih8_bdfu7QUuncD-DzV-u3ZkWIYweB3_-LfqItInpZTTq8qVHi2R_-WhJRzuNdjx0aERmzjLSgFMkUBHFj1ar28CyGrqqLfPOKEZnY2OIJC8DvfiD0pbbqgfddZMfuK82GwmlQxQDH8FSL5-Sndm9Q2Tars_U2Dcg2MI0GkigQ\n.youtube.com	TRUE	/	TRUE	1810702187	__Secure-ROLLOUT_TOKEN	CJaQpZyJz5z7LBD_6r3MscyWAxjWh4zK35WYAw%3D%3D\n.youtube.com	TRUE	/	TRUE	1826687052	__Secure-1PSIDTS	sidts-CjUBnJZzahcr42R4x_7Zj4GJv-W9dgr89arv9mpRWv9Yp-s6u5sX6e4cEO8MBiYrLn42XR0C-hAA\n.youtube.com	TRUE	/	TRUE	1826687052	__Secure-3PSIDTS	sidts-CjUBnJZzahcr42R4x_7Zj4GJv-W9dgr89arv9mpRWv9Yp-s6u5sX6e4cEO8MBiYrLn42XR0C-hAA\n.youtube.com	TRUE	/	FALSE	1826687336	SIDCC	APD_SKED07G1zxti3ZjXip90qkkwMBVXYmHixSY726m5Xh6KRLJAf1DYxbisD86ESaDVnGoZPg\n.youtube.com	TRUE	/	TRUE	1826687336	__Secure-1PSIDCC	APD_SKGaBYsQw4WC7n859CZkaTB-mp78nB6snj2tRoOmenDptnD91RULajiEcU1FcuoOgrqAkQ\n.youtube.com	TRUE	/	TRUE	1826687336	__Secure-3PSIDCC	APD_SKGusnzEIgeQkqZ0I9t8Cm7NGcvA4kQyH7dFo2-vAObtvVSs3nDX614MKT2zly5hF9YZ2g'''

import os, tempfile, json, threading, time, shutil
from pathlib import Path
from flask import Flask, request, send_file, jsonify

app = Flask(__name__)
DOWNLOAD_DIR = Path(tempfile.mkdtemp())

@app.route("/health")
def health():
    return jsonify({"status": "ok"})

@app.route("/download", methods=["POST"])
def download_video():
    data = request.json or {}
    url = data.get("url")
    quality = data.get("quality", "720")
    if not url:
        return jsonify({"error": "url required"}), 400
    try:
        import yt_dlp
        folder = DOWNLOAD_DIR / f"dl_{int(time.time()*1000)}"
        folder.mkdir(parents=True, exist_ok=True)
        cookie_file = folder / "cookies.txt"
        cookies = YOUTUBE_COOKIES.strip()
        if cookies:
            if not cookies.startswith("# Netscape"):
                cookies = "# Netscape HTTP Cookie File\n" + cookies
            cookie_file.write_text(cookies)
        params = {
            "noplaylist": True, "restrictfilenames": True,
            "outtmpl": str(folder / "source.%(ext)s"),
            "format": "bv*+ba/b",
            "format_sort": [f"res:{quality}", "fps:30", "proto", "vcodec:h264"],
            "merge_output_format": "mp4", "quiet": True, "no_warnings": True,
            "concurrent_fragment_downloads": 4, "socket_timeout": 30,
            "retries": 3, "cachedir": False,
            "match_filter": yt_dlp.utils.match_filter_func("!is_live"),
        }
        if cookie_file.exists():
            params["cookiefile"] = str(cookie_file)
        with yt_dlp.YoutubeDL(params) as dl:
            meta = dl.extract_info(url, download=True)
        files = [p for p in folder.glob("source.*") if p.suffix.lower() in (".mp4",".webm",".mkv")]
        if not files:
            return jsonify({"error": "No output file"}), 500
        video = max(files, key=lambda p: p.stat().st_size)
        resp = send_file(str(video), mimetype="video/mp4", as_attachment=True)
        def cleanup():
            time.sleep(300)
            shutil.rmtree(folder, ignore_errors=True)
        threading.Thread(target=cleanup, daemon=True).start()
        return resp
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/info", methods=["POST"])
def info():
    data = request.json or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "url required"}), 400
    try:
        import yt_dlp
        params = {"noplaylist": True, "quiet": True}
        cookie_file = DOWNLOAD_DIR / "c.txt"
        cookies = YOUTUBE_COOKIES.strip()
        if cookies:
            if not cookies.startswith("# Netscape"):
                cookies = "# Netscape HTTP Cookie File\n" + cookies
            cookie_file.write_text(cookies)
            params["cookiefile"] = str(cookie_file)
        with yt_dlp.YoutubeDL(params) as dl:
            m = dl.extract_info(url, download=False)
            return jsonify({"title": m.get("title"), "duration": m.get("duration")})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Start server with ngrok
from pyngrok import ngrok, conf
try:
    ngrok.set_auth_token(NGROK_AUTH_TOKEN)
except Exception:
    pass  # Token already set in /root/.config/ngrok/ngrok.yml, ignore safely

try:
    ngrok.kill()  # Close any stale tunnel before starting fresh
except Exception:
    pass

tunnel = ngrok.connect(5000)
print("=" * 50)
print(f"VIRALO YouTube Proxy LIVE!")
print(f"URL: {tunnel.public_url}")
print(f"")
print(f"Set this on Vercel as YOUTUBE_PROXY:")
print(f"  {tunnel.public_url}")
print("=" * 50)
app.run(port=5000)
