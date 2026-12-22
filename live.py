from streamlit.testing.v1 import AppTest
for term,loc in (("data analyst","Indonesia"),("admin","Surabaya")):
    a=AppTest.from_file("app.py",default_timeout=150).run()
    a.text_input[0].set_value(term); a.text_input[1].set_value(loc)
    next(b for b in a.button if b.label=="Cari lowongan").click(); a.run()
    j=a.session_state["jobs"]
    r=f"{term}/{loc}: exc={[e.value for e in a.exception]} head={[s.value for s in a.subheader][:1]} cap={[c.value for c in a.caption][1:2]} warn={[w.value for w in a.warning][:2]} salary={int((j.salary!='Tidak disebut').sum())}/{len(j)} umk={j.umk_check.value_counts().to_dict()} work={j['Work Type'].value_counts().to_dict()} match={j.match.value_counts().to_dict()} rows={j[['title','location','salary','umk_check','date_posted','source']].head(6).values.tolist()}"
    print(r); print("::notice title=live::"+r.replace("%","%25").replace("\n"," ")[:3500])
