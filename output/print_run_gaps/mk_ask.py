import pandas as pd
A=pd.read_csv('ask_list_by_archive.csv',dtype={'ca_lccn':str})
order=[('KS','Newspapers.com KSHS (Kansas Digital Newspapers)','KSHS (Kansas Historical Society): Kansas papers on Newspapers.com, page images + OCR'),
('IA','Advantage Archives (IA library sites)','SHSI + Advantage Archives: Iowa library sites (listed as town archives; confirm the titles)'),
('IA','microfilm only','SHSI microfilm (possibly already scanned by Advantage under the 2017 SHSI deal)'),
('NE','UNL Nebraska Newspapers','UNL CDRH: Nebraska Newspapers (open; can fetch directly)'),
('NE','Advantage Archives (NE library sites)','Advantage Archives / History Nebraska: Nebraska library sites'),
('NE','microfilm only','History Nebraska microfilm'),
('MI','CMU Digital Michigan Newspapers','CMU Clarke: Digital Michigan Newspapers'),
('MI','MI other free/local sites (CMU portal list)','Michigan local library sites (from the CMU portal list)'),
('MI','MI other sites, pay (NewsBank/GenealogyBank/NA/Newspapers.com)','Michigan pay sites'),
('MI','microfilm only','Library of Michigan / CMU Clarke microfilm'),
('OH','Internet Archive newspaperarchive mirror','Internet Archive newspaperarchive mirror (ask IA)'),
('OH','microfilm only','Ohio History Connection: microfilm, and ask whether Ohio Memory / NDNP-Ohio (2025 award) holds these')]
L=['# Ask lists by archive (paste-ready)','',
 'One title per missing year (the CA title itself where it was alive, else a weekly in the same lineage). Per line: title [LCCN] years -- paper-weeks needed -- share of CA issues read so far that carry a local market report.',
 'Ranked by missing paper-weeks x local-price yield (x2 for years within 5 years of rail arrival). Full list: ask_list_by_archive.csv.','']
for st,g,head in order:
    d=A[(A.state==st)&(A.archive_group==g)].sort_values('score',ascending=False)
    if not len(d): continue
    L+=[f'## {st}: {head}',f'{len(d)} papers, {d.paper_weeks.sum():,} paper-weeks, ~{d.pages_est.sum():,} pages.','']
    for r in d.head(15).itertuples():
        ls = f' -- local prices in {r.local_price_share:.0%} of {r.read_issues} CA issues read' if r.local_price_share==r.local_price_share else ''
        L.append(f'- **{r.town.title()}**: {r.titles_to_request} -- {r.paper_weeks:,} weeks{ls}')
    L.append('')
open('ask_lists.md','w').write('\n'.join(L))
