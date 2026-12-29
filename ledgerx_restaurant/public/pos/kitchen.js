/* Kitchen display: tickets of the open orders of one branch, polled every few seconds. */
(function () {
	"use strict";
	const RX = window.RX;
	const h = RX.h;
	const S = { profile: null, branch: null, station: "", tickets: [], stations: [], busy: false, timer: null, seen: {} };
	const $ = function (id) { return document.getElementById(id); };
	const NEXT = { New: ["Preparing", "ابدأ"], Preparing: ["Ready", "جاهز"], Ready: ["Served", "تم التقديم"] };
	const STATUS_AR = { New: "جديد", Preparing: "قيد التحضير", Ready: "جاهز" };

	function floorRole() {
		const mine = S.profile.roles || [];
		return ["Restaurant Waiter", "Restaurant Cashier", "Restaurant Manager", "Restaurant Admin", "System Manager"].some(function (r) { return mine.indexOf(r) >= 0; });
	}
	function kitchenRole() {
		const mine = S.profile.roles || [];
		return ["Restaurant Kitchen", "Restaurant Manager", "Restaurant Admin", "System Manager"].some(function (r) { return mine.indexOf(r) >= 0; });
	}

	function ageMinutes(since) {
		if (!since) return 0;
		return Math.max(0, Math.floor((Date.now() - new Date(String(since).replace(" ", "T")).getTime()) / 60000));
	}

	function render() {
		$("station").innerHTML = '<option value="">كل المحطات</option>' + S.stations.map(function (s) {
			return '<option value="' + h(s) + '"' + (s === S.station ? " selected" : "") + ">" + h(s) + "</option>";
		}).join("");
		const el = $("tickets");
		if (!S.tickets.length) { el.innerHTML = '<p class="rx-empty rx-empty-big">لا توجد طلبات في المطبخ الآن.</p>'; return; }
		el.innerHTML = S.tickets.map(function (t) {
			const late = t.lines.some(function (l) { return l.late; });
			const title = t.channel === "Dine-in" ? "طاولة " + h(t.table || "") : h({ Takeaway: "استلام", Delivery: "توصيل", Aggregator: "تطبيق" }[t.channel] || t.channel);
			return '<article class="rx-kt' + (late ? " late" : "") + '"><header><b>' + title + "</b><span>" + ageMinutes(t.since) + " د</span></header><small>" + h(t.order) + "</small><ul>" +
				t.lines.map(function (l) {
					const nx = NEXT[l.kitchen_status];
					const can = nx && (nx[0] === "Served" ? floorRole() : kitchenRole());
					return '<li class="st-' + h(l.kitchen_status) + (l.late ? " late" : "") + '"><div><b>' + h(l.qty) + " × " + h(l.menu_item) + "</b>" +
						(l.modifiers_text ? "<small>" + h(l.modifiers_text) + "</small>" : "") + (l.note ? "<small>" + h(l.note) + "</small>" : "") +
						"<em>" + h(STATUS_AR[l.kitchen_status] || "") + (l.station ? " · " + h(l.station) : "") + "</em></div>" +
						(can ? '<button type="button" class="rx-btn rx-btn-primary" data-order="' + h(t.order) + '" data-line="' + h(l.name) + '" data-to="' + nx[0] + '">' + h(nx[1]) + "</button>" : "") + "</li>";
				}).join("") + "</ul></article>";
		}).join("");
	}

	async function load() {
		if (!S.branch || S.busy) return;
		S.busy = true;
		try {
			const r = await RX.call("kitchen_board", { branch: S.branch, station: S.station || null });
			S.tickets = r.tickets; S.stations = r.stations;
			const fresh = S.tickets.some(function (t) { return t.lines.some(function (l) { const k = l.name + l.kitchen_status; const isNew = l.kitchen_status === "New" && !S.seen[l.name]; S.seen[l.name] = k; return isNew; }); });
			render();
			if (fresh && S.armed) beep();
			S.armed = true;
		} catch (e) { RX.fail(e); } finally { S.busy = false; }
	}

	function beep() {
		try {
			const C = window.AudioContext || window.webkitAudioContext;
			if (!C) return;
			const ctx = new C(), o = ctx.createOscillator(), g = ctx.createGain();
			o.connect(g); g.connect(ctx.destination); o.frequency.value = 880; g.gain.value = 0.08;
			o.start(); setTimeout(function () { o.stop(); ctx.close(); }, 180);
		} catch (e) { /* the browser may block sound until the first tap */ }
	}

	async function boot() {
		try {
			S.profile = await RX.call("pos_profile");
		} catch (e) { RX.fail(e); return; }
		$("brand").textContent = S.profile.brand || "مطاعم LedgerX";
		const sel = $("branch");
		sel.innerHTML = S.profile.branches.map(function (b) { return '<option value="' + h(b.name) + '">' + h(b.name) + "</option>"; }).join("");
		if (!S.profile.branches.length) { RX.flash("لا يوجد فرع مفعّل لك", "err"); return; }
		const saved = RX.store.get("rx_branch");
		S.branch = S.profile.branches.some(function (b) { return b.name === saved; }) ? saved : S.profile.branches[0].name;
		sel.value = S.branch;
		await load();
		S.timer = setInterval(function () { if (!document.hidden) load(); }, 6000);
	}

	document.addEventListener("click", async function (ev) {
		const b = ev.target.closest("button[data-line]");
		if (!b || S.busy) return;
		b.disabled = true;
		try { await RX.call("kitchen_move", { order: b.dataset.order, line: b.dataset.line, to_status: b.dataset.to }, true); } catch (e) { RX.fail(e); }
		await load();
	});
	$("branch").addEventListener("change", function (ev) { S.branch = ev.target.value; RX.store.set("rx_branch", S.branch); S.seen = {}; S.armed = false; load(); });
	$("station").addEventListener("change", function (ev) { S.station = ev.target.value; load(); });
	$("logout").addEventListener("click", RX.logout);
	boot();
})();
