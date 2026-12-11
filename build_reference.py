#!/usr/bin/env python3
"""
Build reference/banks.json: real banks (name + head-office BIC) per country, for positive test cases.

Source snapshot: https://github.com/PeterNotenboom/SwiftCodes (MIT licence, last updated 2019-08).
Usage:  git clone --depth 1 https://github.com/PeterNotenboom/SwiftCodes
        python3 build_reference.py SwiftCodes/AllCountries reference/banks.json

Two tiers, recorded per bank in "selection":
  curated  major banks listed by hand below (current names); each BIC is confirmed to exist in the snapshot.
  auto     for all other countries: institutions ranked by number of listed offices, after dropping central
           banks, non-banks, test BICs (8th character 0) and non-connected BICs (8th character 1).
           Not individually verified; the snapshot is from 2019, so some banks have since merged or closed.
"""
import collections, html, json, os, re, sys
src, out = sys.argv[1], sys.argv[2]
N = 3
CURATED = {
 "US": [("CHASUS33", "JPMorgan Chase Bank"), ("BOFAUS3N", "Bank of America"), ("WFBIUS6S", "Wells Fargo Bank"), ("CITIUS33", "Citibank")],
 "CA": [("BOFMCAM2", "Bank of Montreal"), ("NOSCCATT", "Bank of Nova Scotia"), ("ROYCCAT2", "Royal Bank of Canada"), ("TDOMCATT", "Toronto-Dominion Bank"), ("BNDCCAMM", "National Bank of Canada"), ("CIBCCATT", "Canadian Imperial Bank of Commerce")],
 "GB": [("BARCGB22", "Barclays Bank"), ("LOYDGB2L", "Lloyds Bank"), ("NWBKGB2L", "National Westminster Bank"), ("MIDLGB22", "HSBC Bank")],
 "IN": [("SBININBB", "State Bank of India"), ("HDFCINBB", "HDFC Bank"), ("ICICINBB", "ICICI Bank"), ("AXISINBB", "Axis Bank"), ("PUNBINBB", "Punjab National Bank")],
 "JP": [("MHCBJPJT", "Mizuho Bank"), ("BOTKJPJT", "MUFG Bank"), ("SMBCJPJT", "Sumitomo Mitsui Banking Corporation"), ("DIWAJPJT", "Resona Bank")],
 "HK": [("SCBLHKHH", "Standard Chartered Bank (Hong Kong)"), ("HSBCHKHH", "Hongkong and Shanghai Banking Corporation"), ("BKCHHKHH", "Bank of China (Hong Kong)"), ("HASEHKHH", "Hang Seng Bank")],
 "SG": [("DBSSSGSG", "DBS Bank"), ("OCBCSGSG", "Oversea-Chinese Banking Corporation"), ("UOVBSGSG", "United Overseas Bank")],
 "NG": [("ABNGNGLA", "Access Bank"), ("GTBINGLA", "Guaranty Trust Bank"), ("FBNINGLA", "First Bank of Nigeria"), ("UNAFNGLA", "United Bank for Africa"), ("ZEIBNGLA", "Zenith Bank")],
 "BR": [("BRASBRRJ", "Banco do Brasil"), ("BBDEBRSP", "Banco Bradesco"), ("ITAUBRSP", "Itau Unibanco"), ("CEFXBRSP", "Caixa Economica Federal"), ("BSCHBRSP", "Banco Santander (Brasil)")],
 "AU": [("CTBAAU2S", "Commonwealth Bank of Australia"), ("NATAAU33", "National Australia Bank"), ("ANZBAU3M", "Australia and New Zealand Banking Group"), ("WPACAU2S", "Westpac Banking Corporation")],
 "NZ": [("ANZBNZ22", "ANZ Bank New Zealand"), ("BKNZNZ22", "Bank of New Zealand"), ("ASBBNZ2A", "ASB Bank"), ("WPACNZ2W", "Westpac New Zealand")],
 "ZA": [("ABSAZAJJ", "Absa Bank"), ("SBZAZAJJ", "Standard Bank of South Africa"), ("FIRNZAJJ", "FirstRand Bank"), ("NEDSZAJJ", "Nedbank")],
 "MX": [("BCMRMXMM", "BBVA Mexico"), ("BNMXMXMM", "Banco Nacional de Mexico"), ("MENOMXMT", "Banco Mercantil del Norte")],
 "CN": [("ICBKCNBJ", "Industrial and Commercial Bank of China"), ("BKCHCNBJ", "Bank of China"), ("PCBCCNBJ", "China Construction Bank"), ("ABOCCNBJ", "Agricultural Bank of China")],
 "KR": [("KOEXKRSE", "KEB Hana Bank"), ("CZNBKRSE", "Kookmin Bank"), ("SHBKKRSE", "Shinhan Bank"), ("HVBKKRSE", "Woori Bank")],
 "TH": [("BKKBTHBK", "Bangkok Bank"), ("KASITHBK", "Kasikornbank"), ("SICOTHBK", "Siam Commercial Bank"), ("KRTHTHBK", "Krung Thai Bank")],
 "TW": [("BKTWTWTP", "Bank of Taiwan"), ("CTCBTWTP", "CTBC Bank"), ("ICBCTWTP", "Mega International Commercial Bank")],
 "AR": [("NACNARBA", "Banco de la Nacion Argentina"), ("GABAARBA", "Banco de Galicia y Buenos Aires"), ("BFRPARBA", "BBVA Argentina")],
 "PE": [("BCPLPEPL", "Banco de Credito del Peru"), ("BCONPEPL", "BBVA Peru"), ("BINPPEPL", "Interbank")],
 "RU": [("SABRRUMM", "Sberbank"), ("VTBRRUMM", "VTB Bank")],
 "KE": [("KCBLKENX", "KCB Bank Kenya"), ("EQBLKENA", "Equity Bank Kenya"), ("SCBLKENX", "Standard Chartered Bank Kenya")],
 "PH": [("BOPIPHMM", "Bank of the Philippine Islands"), ("BNORPHMM", "BDO Unibank"), ("MBTCPHMM", "Metropolitan Bank and Trust Company")],
 "ID": [("BMRIIDJA", "Bank Mandiri"), ("CENAIDJA", "Bank Central Asia"), ("BNINIDJA", "Bank Negara Indonesia"), ("BRINIDJA", "Bank Rakyat Indonesia")],
 "MY": [("MBBEMYKL", "Malayan Banking (Maybank)"), ("CIBBMYKL", "CIMB Bank"), ("PBBEMYKL", "Public Bank")],
 "VN": [("BFTVVNVX", "Vietcombank"), ("ICBVVNVX", "VietinBank"), ("BIDVVNVX", "BIDV")],
 "BD": [("IBBLBDDH", "Islami Bank Bangladesh"), ("BSONBDDH", "Sonali Bank"), ("DBBLBDDH", "Dutch-Bangla Bank")],
 "LK": [("BCEYLKLX", "Bank of Ceylon"), ("CCEYLKLX", "Commercial Bank of Ceylon"), ("HBLILKLX", "Hatton National Bank")],
 "GH": [("GHCBGHAC", "GCB Bank"), ("ECOCGHAC", "Ecobank Ghana"), ("SCBLGHAC", "Standard Chartered Bank Ghana")],
 "EG": [("NBEGEGCX", "National Bank of Egypt"), ("BMISEGCX", "Banque Misr"), ("CIBEEGCX", "Commercial International Bank")],
 "TZ": [("CORUTZTZ", "CRDB Bank"), ("NMIBTZTZ", "NMB Bank"), ("NLCBTZTX", "National Bank of Commerce")],
 "UG": [("SBICUGKX", "Stanbic Bank Uganda"), ("CERBUGKA", "Centenary Bank")],
 "CO": [("COLOCOBM", "Bancolombia"), ("BBOGCOBB", "Banco de Bogota")],
 "CL": [("BCHICLRM", "Banco de Chile"), ("BSCHCLRM", "Banco Santander Chile"), ("BKSACLRM", "Scotiabank Chile")],
 "NP": [("NARBNPKA", "Nabil Bank"), ("NSBINPKA", "Nepal SBI Bank")],
 "ET": [("CBETETAA", "Commercial Bank of Ethiopia"), ("DASHETAA", "Dashen Bank"), ("AWINETAA", "Awash Bank")],
}
BIC = re.compile(r"^[A-Z0-9]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
SKIP = re.compile(r"CENTRAL BANK|BANQUE CENTRALE|BANCO CENTRAL|RESERVE BANK|FEDERAL RESERVE|MONETARY AUTHORITY|TREASURY|MINISTRY|"
    r"SECURITIES|ASSET MANAGEMENT|INSURANCE|ASSURANCE|INVESTMENT|FUND|BROKER|EXCHANGE|CLEARING|CLEAR\b|DEPOSITORY|CAPITAL|"
    r"TRUST COMPANY|TRUSTLINK|PENSION|LEASING|CUSTOD|STOCK|ADVIS|PAYMENT SYSTEM|SETTLEMENT|TEST|CORPORATION OF|TECHNOLOG|"
    r"BANK FOR INTERNATIONAL|DEVELOPMENT BANK|BANQUE DES ETATS|EUROCLEAR|CALASTONE|S\.W\.I\.F\.T|HEADQUARTERS|WESTERN UNION|"
    r"MONEYGRAM|NARODNA BANKA|NATIONAL BANK OF THE REPUBLIC|NORGES BANK|BANCO DE ESPANA|SUOMEN PANKKI|BANQUE DE FRANCE|"
    r"BUNDESBANK|BANCA D'ITALIA|GROEP|BUSINESS SERV|FORMERLY|GESTION|BANCO NACIONAL DE ANGOLA|BANCO DE GUATEMALA|"
    r"BANQUE DE LA REPUBLIQUE|BANQUE DU LIBAN|BANCO DE LA REPUBLICA|BANK AL-MAGHRIB|BANCO DE MOCAMBIQUE|BANK INDONESIA|"
    r"BANGKO SENTRAL|AND SONS|NATIONAL BANK OF (CAMBODIA|ETHIOPIA|RWANDA|ANGOLA|TAJIKISTAN|KAZAKHSTAN|UKRAINE|BELARUS|"
    r"MOLDOVA|SERBIA|ROMANIA|POLAND|SLOVAKIA|KYRGYZ|GEORGIA|LIBERIA)|NEPAL RASTRA|STATE BANK OF (PAKISTAN|VIETNAM)|"
    r"DA AFGHANISTAN|BANK NEGARA MALAYSIA|BANK OF THAILAND|BANK OF KOREA|BANK OF JAPAN|BANK OF ENGLAND", re.I)
NOT_CENTRAL = {"CN", "IN", "BT", "IE", "GE", "CY", "MV", "KI", "TW", "PS", "KH", "SY"}
res = {}; dropped = []
for fn in sorted(os.listdir(src)):
    if not fn.endswith(".json"): continue
    d = json.load(open(os.path.join(src, fn), encoding="utf-8"))
    cc = d["country_code"].upper(); cname = d.get("country", "").upper()
    seen = {}
    inst = collections.defaultdict(lambda: {"n": 0, "head": None, "name": None})
    for r in d["list"]:
        b = (r.get("swift_code") or "").strip().upper()
        name = " ".join(html.unescape(r.get("bank") or "").split())
        if not BIC.match(b) or b[4:6] != cc: continue
        seen.setdefault(b[:8], name)
        if b[7] in "01" or not name or SKIP.search(name): continue
        if cc not in NOT_CENTRAL and cname and re.search(r"\bBANK OF (THE )?" + re.escape(cname) + r"\b", name.upper()): continue
        i = inst[b[:4]]; i["n"] += 1
        if (len(b) == 8 or b.endswith("XXX")) and i["head"] is None:
            i["head"], i["name"] = b[:8], name
    if cc in CURATED:
        ok = [{"bic": b, "name": n, "selection": "curated", "snapshot_name": seen[b]} for b, n in CURATED[cc] if b in seen]
        dropped += [(cc, b) for b, _ in CURATED[cc] if b not in seen]
        if ok: res[cc] = ok; continue
    top = sorted((v for v in inst.values() if v["head"]), key=lambda v: (-v["n"], v["head"]))[:N]
    if top: res[cc] = [{"bic": v["head"], "name": v["name"], "selection": "auto"} for v in top]
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
json.dump({"_source": "PeterNotenboom/SwiftCodes (MIT licence), snapshot 2019-08. Built by build_reference.py.", "banks": res},
          open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
print(len(res), "countries,", sum(len(v) for v in res.values()), "banks;",
      sum(1 for v in res.values() if v[0]["selection"] == "curated"), "countries curated")
if dropped: print("curated BICs not found in snapshot (dropped):", dropped)
