(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const hb = id => byId('hb-netto-' + id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);
  const count = new Intl.NumberFormat('tr-TR');
  const currency = new Intl.NumberFormat('tr-TR', {style:'currency', currency:'TRY', maximumFractionDigits:2});
  const money = value => value != null && value !== '' && Number.isFinite(Number(value)) ? currency.format(value) : '—';
  const dateTime = new Intl.DateTimeFormat('tr-TR', {dateStyle:'short', timeStyle:'short', timeZone:'Europe/Istanbul'});
  function instant(value) {
    if (!value) return NaN;
    const s = String(value).replace(' ', 'T');
    return Date.parse(/[zZ]$|[+-]\d\d:?\d\d$/.test(s) ? s : s + '+03:00');
  }
  function displayDate(value) {
    const ms = instant(value);
    return Number.isFinite(ms) ? dateTime.format(ms) : '—';
  }
  function dateInput(value) {
    const ms = instant(value);
    return Number.isFinite(ms) ? new Date(ms + 3 * 3600000).toISOString().slice(0,16) : '';
  }
  const state = {options:null, rows:null, selected:new Set(), page:0, plan:null, busy:false, outcome:null};
  const pageSize = 20;
  const states = {
    onaylandi:'Onaylandı', bekliyor:'Panel doğrulaması bekleniyor', belirsiz:'Sonuç doğrulanamadı',
    gonderiliyor:'Gönderiliyor', reddedildi:'Reddedildi'
  };

  async function api(action, values) {
    const response = await fetch('/api/hb/netto/' + action, {
      method: values === undefined ? 'GET' : 'POST',
      headers: values === undefined ? undefined : {'Content-Type':'application/json'},
      body: values === undefined ? undefined : JSON.stringify(values), cache:'no-store'
    });
    let data;
    try { data = await response.json(); }
    catch { throw Error('Sunucudan kupon bilgisi alınamadı.'); }
    if (action === 'olustur' && data && (data.durum || data.kayit)) return data;
    if (!response.ok || data?.status !== 'ok') {
      throw Error(data?.mesaj || data?.hata || 'Kupon bilgisi alınamadı.');
    }
    return data;
  }
  function notice(node, message, type = '') {
    node.textContent = message || '';
    node.dataset.tur = type;
  }
  function summary(items) {
    return '<dl class="hb-netto-ozet">' + items.map(([name, value]) =>
      '<div><dt>' + escape(name) + '</dt><dd>' + escape(value) + '</dd></div>').join('') + '</dl>';
  }
  function conditions(s) {
    const items = [['Alışveriş Alt Limiti',money(s.altLimit)], ['Kupon Tutarı',money(s.tutar)],
      ['Kupon Bütçesi',money(s.butce)], ['Kullanılabilecek Kupon',count.format(s.kullanim)],
      ['Başlangıç',displayDate(s.baslangic)], ['Bitiş',displayDate(s.bitis)]];
    if (s.min_kar_tl != null) items.push(['Minimum Kâr (₺)',money(s.min_kar_tl)]);
    if (s.min_kar_yuzde != null) items.push(['Minimum Kâr (%)','%' + count.format(s.min_kar_yuzde)]);
    return summary(items);
  }
  function schemaForm() {
    return `<div class="card">
      <div class="card-head"><h4 class="card-title"><svg aria-hidden="true"><use href="#i-tag"/></svg>Hedef Kitleye Özel Kupon</h4></div>
      <div class="card-body">
        <p class="hb-netto-aciklama">Tüm Hepsiburada müşterileri seçtiğiniz ürünlerde kupon kullanabilir. Seçilen ürünün tüm varyantları kapsama girer. İndirim tutarını mağaza karşılar.</p>
        <form id="hb-netto-form"><fieldset id="hb-netto-ayarlar" disabled>
          <div class="dn-n11-alanlar">
            <label>Alışveriş Alt Limiti (₺)<select id="hb-netto-alt" required></select></label>
            <label>Kupon Tutarı (₺)<select id="hb-netto-tutar" required></select></label>
            <label>Kupon Bütçesi (₺)<input id="hb-netto-butce" type="number" step="1" required></label>
            <label>Başlangıç · Türkiye Saati<input id="hb-netto-bas" type="datetime-local" required></label>
            <label>Bitiş · Türkiye Saati<input id="hb-netto-bit" type="datetime-local" required></label>
            <label>Minimum Kâr (₺)<input id="hb-netto-min-tl" type="number" min="0" step="0.01" required></label>
            <label>Minimum Kâr (%)<input id="hb-netto-min-yz" type="number" min="0" max="100" step="0.01" required></label>
          </div>
          <button type="submit" class="btn btn-primary" style="margin-top:12px">Uygun Ürünleri Listele</button>
        </fieldset></form>
        <div id="hb-netto-mesaj" class="dn-n11-bildirim" role="status"></div>
        <button type="button" id="hb-netto-tekrar" class="btn btn-sm" hidden>Kupon Seçeneklerini Yeniden Yükle</button>
        <section id="hb-netto-secim" class="hb-netto-sekme" hidden aria-labelledby="hb-netto-urun-baslik">
          <h4 id="hb-netto-urun-baslik">Ürün Seçimi</h4>
          <div class="dn-n11-satir"><input class="dn-n11-sec hb-netto-ara" type="search" id="hb-netto-ara" aria-label="Ürün ara" placeholder="Ürün adı, SKU veya satıcı kodu">
            <label><input type="checkbox" id="hb-netto-engelli"> Uygun Olmayanları Göster</label></div>
          <div id="hb-netto-tablo" class="hb-netto-tablo"></div>
          <div class="dn-n11-satir"><button type="button" class="btn btn-xs" id="hb-netto-once" aria-label="Önceki ürün sayfası">‹</button>
            <span id="hb-netto-sayfa" class="dn-n11-alt"></span><button type="button" class="btn btn-xs" id="hb-netto-sonra" aria-label="Sonraki ürün sayfası">›</button>
            <button type="button" class="btn btn-sm" id="hb-netto-sayfa-sec">Bu Sayfadaki Uygunları Seç</button>
            <button type="button" class="btn btn-sm" id="hb-netto-temizle">Seçimi Temizle</button></div>
          <div class="nt-alt"><span id="hb-netto-sayi" role="status" style="flex:1"></span>
            <button type="button" class="btn btn-primary" id="hb-netto-onizle" disabled>Seçimi Önizle</button></div>
        </section>
        <section id="hb-netto-plan" class="hb-netto-sekme" hidden aria-labelledby="hb-netto-plan-baslik">
          <h4 id="hb-netto-plan-baslik" tabindex="-1">Kupon Önizlemesi</h4>
          <div id="hb-netto-plan-ozet"></div>
          <div class="nt-alt">
            <button type="button" class="btn" id="hb-netto-geri">Ürün Seçimine Dön</button>
            <button type="button" class="btn btn-primary" id="hb-netto-yayin">Kuponu Oluştur</button>
          </div>
        </section>
        <section id="hb-netto-sonuc" class="hb-netto-sekme" hidden>
          <div id="hb-netto-sonuc-not" class="dn-n11-bildirim" role="status" tabindex="-1"></div>
          <div class="dn-n11-satir"><button type="button" class="btn btn-primary" id="hb-netto-donem">Dönem Kampanyaları’nda Görüntüle</button>
            <button type="button" class="btn" id="hb-netto-yeni">Yeni Kupon Hazırla</button></div>
        </section>
      </div>
    </div>`;
  }

  function changeOptions(node, values) {
    node.replaceChildren(new Option('Seçin', ''));
    for (const value of values) node.add(new Option(money(value), String(value)));
  }
  function updateAmounts() {
    const limit = state.options?.limitler.find(item => String(item.altLimit) === hb('alt').value);
    changeOptions(hb('tutar'), limit?.tutarlar || []);
    hb('tutar').disabled = !limit;
  }
  function formValues() {
    return {altLimit:Number(hb('alt').value), tutar:Number(hb('tutar').value), butce:Number(hb('butce').value),
      min_kar_tl:Number(hb('min-tl').value), min_kar_yuzde:Number(hb('min-yz').value),
      baslangic:hb('bas').value + '+03:00', bitis:hb('bit').value + '+03:00'};
  }
  function clearProducts() {
    state.rows = null;
    state.selected.clear();
    state.plan = null;
    state.page = 0;
    hb('ara').value = '';
    hb('engelli').checked = false;
    notice(hb('mesaj'), '');
    refresh();
  }
  function visibleRows() {
    const query = hb('ara').value.trim().toLocaleLowerCase('tr-TR');
    return (state.rows || []).filter(r => (hb('engelli').checked || r.uygun === true) &&
      (!query || [r.ad,r.sku,r.kod].some(x => String(x || '').toLocaleLowerCase('tr-TR').includes(query))));
  }
  function rowsTable(rows, selectable) {
    const head = selectable ? '<th scope="col">Seç</th>' : '';
    return '<table class="tb-tablo"><thead><tr>' + head + '<th scope="col">Ürün</th><th class="num" scope="col">Stok</th>' +
      '<th class="num" scope="col">Satış Fiyatı</th><th class="num" scope="col">Varyant</th>' +
      '<th class="num" scope="col">En Düşük Kâr</th></tr></thead><tbody>' + rows.map(row => {
        const check = '<td><input type="checkbox" data-hb-sku="' + escape(row.sku) + '" aria-label="' +
          escape((row.ad || row.sku) + ' seç') + '"' + (state.selected.has(row.sku) ? ' checked' : '') +
          (row.uygun !== true || state.busy ? ' disabled' : '') + '></td>';
        const code = [row.kod,row.sku].filter(Boolean).join(' · ');
        const reason = row.uygun === false && row.neden ? '<div class="dn-n11-bildirim" data-tur="uyari">' + escape(row.neden) + '</div>' : '';
        return '<tr>' + (selectable ? check : '') + '<td><b>' + escape(row.ad || row.sku) +
          '</b><div class="dn-n11-alt">' + escape(code) + '</div>' + reason +
          '</td><td class="num">' + escape(row.stok ?? '—') + '</td><td class="num">' + money(row.fiyat) +
          '</td><td class="num">' + escape(row.varyantAdedi ?? '—') + '</td><td class="num">' + money(row.kar) + '</td></tr>';
      }).join('') + '</tbody></table>';
  }
  function selectionCount() {
    hb('sayi').textContent = count.format(state.selected.size) + ' ürün seçili';
    hb('onizle').disabled = state.busy || !state.selected.size;
    hb('temizle').disabled = state.busy || !state.selected.size;
  }
  function drawTable() {
    const rows = visibleRows();
    const pages = Math.max(1, Math.ceil(rows.length / pageSize));
    state.page = Math.min(Math.max(0, state.page), pages - 1);
    const start = state.page * pageSize;
    const page = rows.slice(start, start + pageSize);
    hb('tablo').innerHTML = rows.length ? rowsTable(page, true) :
      '<p class="hb-netto-aciklama">Bu filtrelere uyan ürün bulunamadı.</p>';
    hb('sayfa').textContent = (state.page + 1) + ' / ' + pages;
    hb('once').disabled = state.busy || state.page === 0;
    hb('sonra').disabled = state.busy || state.page + 1 >= pages;
    hb('sayfa-sec').disabled = state.busy || !page.some(r => r.uygun === true && !state.selected.has(r.sku));
    selectionCount();
  }
  function refresh() {
    const hasPlan = !!state.plan, sent = !!state.outcome;
    hb('ayarlar').disabled = !state.options || state.busy || hasPlan || sent;
    hb('secim').hidden = state.rows === null || hasPlan || sent;
    hb('plan').hidden = !hasPlan || sent;
    hb('sonuc').hidden = !sent;
    if (!hb('secim').hidden) drawTable();
    if (hasPlan && !sent) {
      hb('plan-ozet').innerHTML = conditions(state.plan.ozet) + '<details><summary>' +
        count.format(state.plan.urunler.length) + ' seçili ürün ve tahmini kârları</summary><div class="hb-netto-tablo">' +
        rowsTable(state.plan.urunler, false) + '</div></details>';
      hb('yayin').textContent = state.options.deneme ? 'Test Kuponunu Oluştur' : 'Kuponu Oluştur';
      hb('yayin').disabled = state.busy;
    }
  }
  async function loadOptions() {
    if (state.busy || state.options) return;
    state.busy = true;
    hb('tekrar').hidden = true;
    notice(hb('mesaj'), 'Hepsiburada kupon seçenekleri yükleniyor…');
    try {
      const d = await api('durum');
      if (typeof d.deneme !== 'boolean' || !Array.isArray(d.limitler) || !d.limitler.length ||
          d.limitler.some(x => !(x.altLimit > 0) || !Array.isArray(x.tutarlar) || !x.tutarlar.length) ||
          !(d.butceMin > 0 && d.butceMax >= d.butceMin)) {
        throw Error('Hepsiburada kupon sınırları doğrulanamadı.');
      }
      state.options = d;
      changeOptions(hb('alt'), d.limitler.map(x => x.altLimit));
      updateAmounts();
      hb('bas').value = dateInput(d.ayar?.baslangic);
      hb('bit').value = dateInput(d.ayar?.bitis);
      hb('min-tl').value = d.ayar?.min_kar_tl ?? 0;
      hb('min-yz').value = d.ayar?.min_kar_yuzde ?? 0;
      hb('butce').min = d.butceMin;
      hb('butce').max = d.butceMax;
      hb('butce').placeholder = money(d.butceMin) + ' – ' + money(d.butceMax);
      hb('mod').hidden = !d.deneme;
      notice(hb('mesaj'), '');
    } catch (error) {
      notice(hb('mesaj'), error.message, 'hata');
      hb('tekrar').hidden = false;
    } finally {
      state.busy = false;
      refresh();
    }
  }

  function blockers(data) {
    return (Array.isArray(data.engeller) ? data.engeller : []).map(x =>
      typeof x === 'string' ? x : [x?.sku, x?.neden || x?.mesaj].filter(Boolean).join(' · ')).filter(Boolean).join(' · ');
  }
  async function preview(selectedOnly) {
    if (state.busy || !state.options || !hb('form').reportValidity()) return;
    const values = formValues();
    if (selectedOnly) {
      if (!state.selected.size) return;
      values.skular = [...state.selected];
    } else clearProducts();
    state.busy = true;
    refresh();
    notice(hb('mesaj'), selectedOnly ? 'Seçilen ürünler doğrulanıyor…' : 'Uygun ürünler ve varyant kârları kontrol ediliyor…');
    try {
      const result = await api('onizleme', values);
      if (result.deneme !== state.options.deneme || !Array.isArray(result.urunler)) throw Error('Önizleme yanıtı doğrulanamadı.');
      if (!selectedOnly) {
        state.rows = result.urunler;
        const suitable = state.rows.filter(r => r.uygun === true).length;
        const other = state.rows.length - suitable;
        const message = count.format(suitable) + ' uygun ürün' + (other ? ' · ' + count.format(other) + ' uygun olmayan ürün' : '');
        notice(hb('mesaj'), [message, blockers(result)].filter(Boolean).join(' · '));
      } else {
        const chosen = state.selected, s = result.ozet;
        const selected = result.urunler.filter(r => chosen.has(r.sku));
        const matches = list => Array.isArray(list) && list.length === chosen.size &&
          new Set(list).size === chosen.size && list.every(sku => chosen.has(sku));
        if (!result.onizlemeId || !s || !matches(s.skular) || !matches(selected.map(r => r.sku)) ||
            selected.some(r => r.uygun !== true) || blockers(result) ||
            ['altLimit','butce','tutar'].some(k => Number(s[k]) !== values[k]) ||
            ['min_kar_tl','min_kar_yuzde'].some(k => s[k] != null && Number(s[k]) !== values[k]) ||
            ['baslangic','bitis'].some(k => instant(s[k]) !== instant(values[k])) ||
            !Number.isInteger(s.kullanim) || s.kullanim < 1) {
          throw Error(blockers(result) || 'Seçilen ürünler veya koşullar değişti. Uygun ürünleri yeniden listeleyin.');
        }
        state.plan = {ozet:{min_kar_tl:values.min_kar_tl, min_kar_yuzde:values.min_kar_yuzde, ...s}, urunler:selected, id:result.onizlemeId};
        notice(hb('mesaj'), '');
      }
    } catch (error) {
      notice(hb('mesaj'), error.message, 'hata');
    } finally {
      state.busy = false;
      refresh();
      if (state.plan) hb('plan-baslik').focus();
    }
  }
  function askConfirmation() {
    const plan = state.plan;
    if (!plan || state.busy || state.outcome) return;
    const test = state.options.deneme;
    const body = '<p><b>' + count.format(plan.urunler.length) + ' seçili ürün</b> · Tüm Hepsiburada müşterilerine özel</p>' +
      conditions(plan.ozet) + '<p>Kullanım seçtiğiniz saatte biter. Hepsiburada kampanya kaydını 5 dakika sonra kapatır.</p>' + (test ? '<div class="nt-uyari">Test ortamı. Bu onay önizleme ortamında bir kupon kaydı oluşturur.</div>' :
        '<div class="nt-uyari">Hepsiburada’da yayımlanan kupon düzenlenemez. Durdurulursa yeniden etkinleştirilemez.</div>');
    window.__NETTO_HB_ONAY_AC(body, test ? 'Test Kuponunu Onayla' : 'Kuponu Onayla', dialog => publish(dialog, plan));
  }
  async function publish(dialog, plan) {
    if (state.busy || state.outcome || state.plan !== plan) return;
    state.busy = true;
    dialog.kilitle(true);
    dialog.not.textContent = state.options.deneme ? 'Test kuponu kaydediliyor…' : 'Hepsiburada’ya gönderiliyor…';
    let status = 'belirsiz', message = '';
    try {
      const result = await api('olustur', {onay:true, onizlemeId:plan.id});
      status = result.durum || result.kayit?.durum || 'belirsiz';
      message = result.mesaj || result.hata || states[status] || 'Kupon durumu doğrulanamadı.';
      if (status === 'onaylandi' && result.status === 'ok' && state.options.deneme) message = 'Test kuponu oluşturuldu.';
    } catch (error) {
      message = 'İsteğin sonucu doğrulanamadı. Dönem Kampanyaları’ndaki Hepsiburada kayıtlarını kontrol edin. ' + error.message;
    } finally {
      state.outcome = status;
      state.plan = null;
      state.busy = false;
      dialog.kilitle(false);
      dialog.kapat();
      notice(hb('sonuc-not'), message, status === 'onaylandi' ? 'tamam' : status === 'reddedildi' ? 'hata' : 'uyari');
      hb('yeni').hidden = ['belirsiz','gonderiliyor'].includes(status);
      refresh();
      hb('sonuc-not').focus();
    }
  }
  let recordsRequest = 0;
  async function donemYukle() {
    const index = ++recordsRequest;
    const message = byId('dn-hb-mesaj'), list = byId('dn-hb-liste');
    const expanded = new Set([...list.querySelectorAll('details[open]')].map(el => el.dataset.id));
    notice(message, 'Hepsiburada kuponları yükleniyor…');
    try {
      const data = await api('kayitlar');
      if (index !== recordsRequest) return;
      if (!Array.isArray(data.kayitlar)) throw Error('Hepsiburada kupon listesi doğrulanamadı.');
      const records = data.kayitlar;
      notice(message, records.length ? count.format(records.length) + (data.deneme ? ' test kupon kaydı' : ' kupon kaydı') :
        (data.deneme ? 'Henüz test kuponu oluşturulmadı.' : 'Henüz bir NETTO NET! kupon kaydı yok.'));
      list.innerHTML = records.map(r => {
        const label = states[r.durum] || r.durum || 'Durum alınamadı';
        const skus = Array.isArray(r.skular) ? r.skular : [];
        const id = String(r.id || '');
        const style = r.durum === 'onaylandi' ? 'b-ok' : r.durum === 'reddedildi' ? 'b-err' : 'b-warn';
        const items = skus.length ? '<p class="hb-netto-aciklama">Kupon kapsamındaki Hepsiburada ürün kodları</p><ul>' +
          skus.map(sku => '<li>' + escape(sku) + '</li>').join('') + '</ul>' : '';
        return '<details class="hb-netto-kayit" data-id="' + escape(id) + '"' + (expanded.has(id) ? ' open' : '') +
          '><summary><strong>' + escape(r.ad || 'NETTO NET! Kuponu') + '</strong> ' +
          '<span class="badge ' + style + '">' + escape(label) + '</span> ' +
          (r.deneme ? '<span class="badge b-mute">Test</span> ' : '') +
          '<span class="dn-n11-alt">' + escape(count.format(r.adet ?? skus.length)) + ' ürün · ' +
          money(r.altLimit) + ' üzerine ' + money(r.tutar) + '</span></summary>' +
          conditions(r) + (r.panelId ? '<p>Panel kupon numarası · ' + escape(r.panelId) + '</p>' : '') +
          items + '</details>';
      }).join('');
    } catch (error) {
      if (index === recordsRequest) notice(message, error.message + ' Yenile düğmesiyle tekrar deneyebilirsiniz.', 'hata');
    }
  }
  function bind() {
    hb('form-alani').innerHTML = schemaForm();
    hb('form').onsubmit = event => { event.preventDefault(); preview(false); };
    hb('form').oninput = clearProducts;
    hb('alt').onchange = updateAmounts;
    hb('tekrar').onclick = loadOptions;
    hb('ara').oninput = hb('engelli').onchange = () => { state.page = 0; drawTable(); };
    hb('once').onclick = () => { state.page--; drawTable(); };
    hb('sonra').onclick = () => { state.page++; drawTable(); };
    hb('tablo').onchange = event => {
      const input = event.target.closest('input[data-hb-sku]');
      if (!input || state.busy || input.disabled) return;
      if (input.checked) state.selected.add(input.dataset.hbSku);
      else state.selected.delete(input.dataset.hbSku);
      selectionCount();
      const start = state.page * pageSize;
      hb('sayfa-sec').disabled = !visibleRows().slice(start, start + pageSize).some(r => r.uygun === true && !state.selected.has(r.sku));
    };
    hb('sayfa-sec').onclick = () => {
      const start = state.page * pageSize;
      visibleRows().slice(start, start + pageSize).filter(row => row.uygun === true).forEach(row => state.selected.add(row.sku));
      drawTable();
    };
    hb('temizle').onclick = () => { state.selected.clear(); drawTable(); };
    hb('onizle').onclick = () => preview(true);
    hb('geri').onclick = () => { state.plan = null; refresh(); hb('onizle').focus(); };
    hb('yayin').onclick = askConfirmation;
    hb('donem').onclick = () => { byId('netto-pazaryeri').close('HB'); window.__NETTO_HB_DONEM_AC(); };
    hb('yeni').onclick = () => {
      state.outcome = null;
      state.options = null;
      hb('form').reset();
      clearProducts();
      loadOptions();
    };
  }
  function ac() {
    if (!hb('form')) bind();
    if (!state.options) loadOptions();
  }
  window.hbNetto = {ac, donemYukle};
})();
