/* Shared helpers of the restaurant screens. Classic script: everything lives on window.RX so no other file
   can collide with a name declared here. */
(function () {
	"use strict";
	const I18N = window.RX_I18N || {};
	const RX = {};

	RX.t = function (s) { return I18N[s] || s; };
	RX.h = function (v) {
		return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	};
	RX.num = function (v) { const n = Number(v); return isFinite(n) ? n : 0; };
	RX.money = function (v) {
		const n = RX.num(v);
		return (Math.round(n * 100) / 100).toLocaleString("ar-EG", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
	};
	RX.store = {
		get: function (k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
		set: function (k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* private window */ } },
	};

	function message(body) {
		try {
			if (body && body._server_messages) {
				const arr = JSON.parse(body._server_messages);
				return arr.map(function (m) { try { return JSON.parse(m).message; } catch (e) { return m; } }).join("\n").replace(/<[^>]+>/g, "");
			}
		} catch (e) { /* fall through */ }
		if (body && body.exc_type === "PermissionError") return "ليس لديك صلاحية لهذا الإجراء";
		return (body && (body.message || body.exception)) || "تعذّر تنفيذ الطلب";
	}

	RX.call = async function (method, args, post) {
		const url = "/api/method/ledgerx_restaurant.api." + method;
		const headers = { "Accept": "application/json" };
		let res;
		try {
			if (post) {
				headers["Content-Type"] = "application/json";
				headers["X-Frappe-CSRF-Token"] = (window.frappe && window.frappe.csrf_token) || "";
				res = await fetch(url, { method: "POST", headers: headers, body: JSON.stringify(args || {}), credentials: "same-origin" });
			} else {
				const q = new URLSearchParams();
				Object.keys(args || {}).forEach(function (k) { if (args[k] != null) q.set(k, args[k]); });
				res = await fetch(url + (q.toString() ? "?" + q.toString() : ""), { headers: headers, credentials: "same-origin" });
			}
		} catch (e) {
			throw new Error("لا يوجد اتصال بالخادم");
		}
		let body = {};
		try { body = await res.json(); } catch (e) { /* not json */ }
		if (res.status === 401 || res.status === 403 && !body._server_messages && !body.exc_type) {
			window.location.href = "/login?redirect-to=" + encodeURIComponent(window.location.pathname);
			throw new Error("انتهت الجلسة");
		}
		if (!res.ok) throw new Error(message(body));
		return body.message;
	};

	let flashTimer = null;
	RX.flash = function (text, kind) {
		const el = document.getElementById("flash");
		if (!el) return;
		el.textContent = text;
		el.className = "rx-flash rx-flash-" + (kind || "ok");
		el.hidden = false;
		clearTimeout(flashTimer);
		flashTimer = setTimeout(function () { el.hidden = true; }, kind === "err" ? 7000 : 2500);
	};
	RX.fail = function (e) { RX.flash(e && e.message ? e.message : String(e), "err"); };

	/* A small dialog: fields = [{name,label,type,value,options,placeholder}] -> Promise of {name: value} or null. */
	RX.ask = function (title, fields, okLabel) {
		return new Promise(function (resolve) {
			const root = document.getElementById("dialog");
			const rows = (fields || []).map(function (f) {
				let input;
				if (f.type === "select") {
					input = '<select name="' + RX.h(f.name) + '">' + (f.options || []).map(function (o) {
						return '<option value="' + RX.h(o.value) + '"' + (String(o.value) === String(f.value) ? " selected" : "") + ">" + RX.h(o.label) + "</option>";
					}).join("") + "</select>";
				} else if (f.type === "textarea") {
					input = '<textarea name="' + RX.h(f.name) + '" rows="3" placeholder="' + RX.h(f.placeholder || "") + '">' + RX.h(f.value || "") + "</textarea>";
				} else {
					input = '<input name="' + RX.h(f.name) + '" type="' + RX.h(f.type || "text") + '" value="' + RX.h(f.value == null ? "" : f.value) +
						'" placeholder="' + RX.h(f.placeholder || "") + '"' + (f.type === "number" ? ' inputmode="decimal" step="any"' : "") + ">";
				}
				return '<label class="rx-field"><span>' + RX.h(f.label) + "</span>" + input + "</label>";
			}).join("");
			root.innerHTML = '<div class="rx-modal-back"><form class="rx-modal" role="dialog" aria-modal="true" aria-label="' + RX.h(title) + '">' +
				'<h2>' + RX.h(title) + "</h2>" + rows +
				'<div class="rx-actions"><button type="button" class="rx-btn rx-btn-quiet" data-cancel>إلغاء</button>' +
				'<button type="submit" class="rx-btn rx-btn-primary">' + RX.h(okLabel || "حفظ") + "</button></div></form></div>";
			const form = root.querySelector("form");
			const first = form.querySelector("input,select,textarea");
			if (first) first.focus();
			function close(val) { root.innerHTML = ""; resolve(val); }
			form.addEventListener("submit", function (ev) {
				ev.preventDefault();
				const out = {};
				new FormData(form).forEach(function (v, k) { out[k] = v; });
				close(out);
			});
			form.querySelector("[data-cancel]").addEventListener("click", function () { close(null); });
			root.querySelector(".rx-modal-back").addEventListener("mousedown", function (ev) { if (ev.target === ev.currentTarget) close(null); });
		});
	};

	/* The guest's receipt: 80 mm paper, right to left, every value escaped. Printed through a hidden frame so the
	   till screen stays as it is; RX.printHtml is its own step so a screen (or a test) can swap it. */
	RX.receiptHtml = function (r) {
		const h = RX.h, m = RX.money;
		const row = function (a, b, cls) { return '<div class="r ' + (cls || "") + '"><span>' + h(a) + "</span><span>" + h(b) + "</span></div>"; };
		let body = '<h1>' + h(r.title) + "</h1>";
		if (r.company && r.company !== r.title) body += '<p class="c">' + h(r.company) + "</p>";
		body += '<p class="c">' + h(r.when || "") + "</p><hr>";
		body += row("الطلب", r.order) + row("الفاتورة", r.invoice);
		if (r.table) body += row("الطاولة", r.table);
		if (r.customer) body += row("العميل", r.customer);
		if (r.phone) body += row("الهاتف", r.phone);
		if (r.address) body += '<p class="s">' + h(r.address) + "</p>";
		body += "<hr>";
		(r.lines || []).forEach(function (l) {
			body += row(l.name + " × " + m(l.qty), m(l.amount));
			if (l.mods) body += '<p class="s">' + h(l.mods) + "</p>";
		});
		body += "<hr>" + row("المجموع", m(r.subtotal));
		if (RX.num(r.discount)) body += row("الخصم", "-" + m(r.discount));
		if (RX.num(r.delivery_fee)) body += row("رسوم التوصيل", m(r.delivery_fee));
		(r.taxes || []).forEach(function (t) { body += row(t.label, m(t.amount)); });
		if (RX.num(r.rounding)) body += row("التقريب", m(r.rounding));
		body += row("الإجمالي", m(r.total), "t") + "<hr>";
		(r.payments || []).forEach(function (p) { body += row(p.mode, m(p.amount)); });
		if (RX.num(r.change)) body += row("المدفوع", m(r.tendered)) + row("الباقي", m(r.change));
		body += '<hr><p class="c">' + h(r.footer) + "</p>";
		return '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>' + h(r.order) + "</title><style>" +
			"@page{size:80mm auto;margin:3mm}body{width:74mm;margin:0;font:13px/1.45 Tahoma,Arial,sans-serif;color:#000}" +
			"h1{font-size:17px;text-align:center;margin:0 0 2px}p{margin:2px 0}.c{text-align:center}.s{font-size:11px;padding-inline-start:8px}" +
			".r{display:flex;justify-content:space-between;gap:8px}.t{font-weight:700;font-size:15px}hr{border:0;border-top:1px dashed #000;margin:5px 0}" +
			"</style></head><body>" + body + "</body></html>";
	};
	RX.printHtml = function (html) {
		const frame = document.createElement("iframe");
		frame.setAttribute("aria-hidden", "true");
		frame.style.cssText = "position:fixed;inset-inline-end:0;bottom:0;width:0;height:0;border:0";
		document.body.appendChild(frame);
		const doc = frame.contentWindow.document;
		doc.open(); doc.write(html); doc.close();
		frame.contentWindow.focus();
		setTimeout(function () {
			try { frame.contentWindow.print(); } catch (e) { /* the browser refused: the receipt stays reachable from the order */ }
			setTimeout(function () { frame.remove(); }, 2000);
		}, 150);
	};
	RX.printReceipt = function (r) { RX.printHtml(RX.receiptHtml(r)); };

	RX.closeDialog = function () { const r = document.getElementById("dialog"); if (r) r.innerHTML = ""; };
	RX.logout = async function () {
		try {
			await fetch("/api/method/logout", { method: "POST", credentials: "same-origin",
				headers: { "X-Frappe-CSRF-Token": (window.frappe && window.frappe.csrf_token) || "" } });
		} catch (e) { /* go to the login page anyway */ }
		window.location.href = "/login";
	};
	window.RX = RX;
})();
