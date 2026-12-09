<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="Munim Payments Desk"></p>

<h1 align="center">Munim Payments Desk</h1>

<p align="center"><i>Padanan bayaran waktu malam untuk pengedar kecil di India; setiap tindakan wang menunggu kelulusan manusia.</i><br>
<a href="https://youtu.be/t9fRrGIbk70"><b>▶︎ Video demo, 136 s</b></a> · <a href="deck/deck.pdf">Dek (PDF)</a> · peti kelulusan dalam talian: <a href="https://aimanmalib.github.io/munim/">Inggeris</a> · <a href="https://aimanmalib.github.io/munim/hi.html">Hindi</a> · <a href="README.md">README penuh (EN)</a></p>

## Ringkasan Bahasa Melayu

Munim ialah ejen terimaan bayaran untuk pengedar kecil di India. Setiap petang kerani akaun (*munim*) perlu tahu siapa sudah
membayar apa: teks WhatsApp dalam Hinglish, nota suara dalam Hindi dan Marathi, gambar slip tulisan tangan, eksport UPI dan penyata
bank. Munim membaca kelima-lima format itu (SIE menyalin nota suara serta membaca gambar slip dan PDF penyata), menukarnya kepada rekod
bertaip (amaun, tarikh, nombor bil) dengan penormal peraturannya sendiri, memadankan
pengirim dengan pelanggan dalam lejar berserta tahap keyakinan, dan BERTANYA bila tidak pasti (cth dua kedai «Gupta»).

Keputusan (terima, separa, tahan, tanya) dibuat ikut peraturan kredit dalam `config/rules.toml` dan sejarah bayaran pelanggan,
dengan sebab bertulis. Balasan ditulis dalam bahasa pengirim dan mesti lulus model guard SIE serta semakan polisi sebelum boleh
dihantar. Apa-apa yang menggerakkan wang (lanjutan kredit, hapus kira) menunggu kelulusan pemilik; tiada apa-apa dihantar keluar.

Semua data ialah sintetik (nama, telefon, UPI, suara dan tulisan tangan direka). Angka penuh, cara menjalankan dan had:
[README.md](README.md). Peti kelulusan statik ada dalam bahasa Inggeris ([dalam talian](https://aimanmalib.github.io/munim/), `site/index.html`) dan Hindi ([dalam talian](https://aimanmalib.github.io/munim/hi.html), `site/hi.html`). Video demo: [YouTube](https://youtu.be/t9fRrGIbk70) · [`video/demo.mp4`](video/demo.mp4) (suara = klon AI suara penulis sendiri) · Dek: [`deck/deck.pdf`](deck/deck.pdf).
