/* Cashier and waiter screen. One IIFE: nothing here is visible to the other scripts of the page. */
(function () {
	"use strict";
	const RX = window.RX;
	const h = RX.h, money = RX.money;

	const S = {
		profile: null, branch: null, menu: null, tables: [], opens: [], order: null,
		pendingTable: null, pendingChannel: null, cat: null, left: "tables", busy: false, seq: 0,
	};
	const $ = function (id) { return document.getElementById(id); };
	const STATUS_AR = { Draft: "جديد", New: "في الانتظار", Preparing: "قيد التحضير", Ready: "جاهز", Served: "تم التقديم", Void: "ملغي" };
	const CHANNEL_AR = { "Dine-in": "صالة", Takeaway: "استلام", Delivery: "توصيل", Aggregator: "تطبيق توصيل" };
	const DELIVERY_AR = { Pending: "قيد الانتظار", "On The Way": "في الطريق", Delivered: "تم التسليم", Failed: "فشل" };

	function hasRole() {
		const mine = (S.profile && S.profile.roles) || [];
		return Array.prototype.slice.call(arguments).some(function (r) { return mine.indexOf(r) >= 0; });
	}
	const isCashier = function () { return hasRole("Restaurant Cashier", "Restaurant Manager", "Restaurant Admin", "System Manager"); };
	const isManager = function () { return hasRole("Restaurant Manager", "Restaurant Admin", "System Manager"); };

	async function guard(fn) {
		if (S.busy) return;
		S.busy = true;
		document.body.classList.add("rx-busy");
		try { return await fn(); } catch (e) { RX.fail(e); } finally { S.busy = false; document.body.classList.remove("rx-busy"); }
	}

	// ---------------------------------------------------------------- loading
	async function boot() {
		await guard(async function () {
			S.profile = await RX.call("pos_profile");
			$("brand").textContent = S.profile.brand || "مطاعم LedgerX";
			$("who").textContent = S.profile.full_name || S.profile.user;
			const sel = $("branch");
			sel.innerHTML = S.profile.branches.map(function (b) {
				return '<option value="' + h(b.name) + '">' + h(b.name) + (b.brand ? " — " + h(b.brand) : "") + "</option>";
			}).join("");
			if (!S.profile.branches.length) { RX.flash("لا يوجد فرع مفعّل لك. أضف فرعاً أو اطلب الصلاحية من المدير.", "err"); return; }
			const saved = RX.store.get("rx_branch");
			S.branch = S.profile.branches.some(function (b) { return b.name === saved; }) ? saved : S.profile.branches[0].name;
			sel.value = S.branch;
			await loadBranch();
		});
	}

	async function loadBranch() {
		const seq = ++S.seq;                       // an older answer arriving late must not overwrite a newer screen
		const r = await Promise.all([RX.call("pos_menu", { branch: S.branch }), RX.call("pos_tables", { branch: S.branch }), RX.call("pos_open_orders", { branch: S.branch })]);
		if (seq !== S.seq) return;
		S.menu = r[0]; S.tables = r[1]; S.opens = r[2];
		if (!S.cat || !S.menu.categories.some(function (c) { return c.name === S.cat; })) S.cat = S.menu.categories.length ? S.menu.categories[0].name : null;
		if (S.order) { try { const o = await RX.call("pos_order", { order: S.order.name }); if (seq !== S.seq) return; S.order = o; } catch (e) { S.order = null; } }
		render();
	}

	async function refresh() { await guard(loadBranch); }

	// ---------------------------------------------------------------- rendering
	function render() { renderLeft(); renderMenu(); renderTicket(); }

	function renderLeft() {
		document.querySelectorAll("[data-left]").forEach(function (b) { b.classList.toggle("on", b.dataset.left === S.left); });
		const el = $("left");
		if (S.left === "tables") {
			const groups = {};
			S.tables.forEach(function (t) { (groups[t.section || "الصالة"] = groups[t.section || "الصالة"] || []).push(t); });
			const names = Object.keys(groups);
			el.innerHTML = names.length ? names.map(function (g) {
				return '<h3 class="rx-sec">' + h(g) + '</h3><div class="rx-tables">' + groups[g].map(function (t) {
					const cur = (S.order && S.order.table === t.name) || S.pendingTable === t.name;
					return '<button type="button" class="rx-table' + (t.order ? " busy" : "") + (cur ? " cur" : "") + '" data-act="table" data-table="' + h(t.name) +
						'" data-order="' + h(t.order || "") + '"><b>' + h(t.table_name) + "</b>" +
						(t.order ? "<span>" + (t.orders && t.orders.length > 1 ? t.orders.length + " فواتير · " : "") + money(t.total) + "</span>" : "<span>" + (t.seats ? h(t.seats) + " مقاعد" : "فارغة") + "</span>") + "</button>";
				}).join("") + "</div>";
			}).join("") : '<p class="rx-empty">لا توجد طاولات لهذا الفرع. أضفها من إعداد المطعم.</p>';
		} else {
			const news = ["Takeaway", "Delivery", "Aggregator"].map(function (c) {
				return '<button type="button" class="rx-btn rx-btn-ghost" data-act="new-order" data-channel="' + c + '">+ ' + h(CHANNEL_AR[c]) + "</button>";
			}).join("");
			el.innerHTML = '<div class="rx-newrow">' + news + "</div>" + (S.opens.length ? '<ul class="rx-list">' + S.opens.map(function (o) {
				return '<li><button type="button" class="rx-row' + (S.order && S.order.name === o.name ? " cur" : "") + '" data-act="open-order" data-order="' + h(o.name) + '">' +
					"<b>" + h(CHANNEL_AR[o.channel] || o.channel) + " · " + h(o.customer || "") + "</b><span>" + money(o.total) + "</span>" +
					(o.delivery_status ? '<em>' + h(DELIVERY_AR[o.delivery_status] || o.delivery_status) + "</em>" : "") +
					(o.partner ? "<em>" + h(o.partner) + (o.external_ref ? " #" + h(o.external_ref) : "") + "</em>" : "") + "</button></li>";
			}).join("") + "</ul>" : '<p class="rx-empty">لا توجد طلبات مفتوحة.</p>');
		}
	}

	function renderMenu() {
		if (!S.menu) return;
		$("cats").innerHTML = S.menu.categories.map(function (c) {
			return '<button type="button" class="rx-chip' + (c.name === S.cat ? " on" : "") + '" data-act="cat" data-cat="' + h(c.name) + '">' + h(c.category_name) + "</button>";
		}).join("");
		const dishes = S.menu.dishes.filter(function (d) { return d.category === S.cat; });
		$("dishes").innerHTML = dishes.length ? dishes.map(function (d) {
			return '<button type="button" class="rx-dish" data-act="dish" data-dish="' + h(d.name) + '"><b>' + h(d.item_name) + "</b><span>" + money(d.rate) + "</span></button>";
		}).join("") : '<p class="rx-empty">لا توجد أطباق في هذا القسم.</p>';
	}

	function renderTicket() {
		const o = S.order, el = $("ticket");
		if (!o && !S.pendingTable && !S.pendingChannel) {
			el.innerHTML = '<p class="rx-empty">اختر طاولة أو افتح طلباً جديداً.</p>';
			return;
		}
		if (!o) {
			el.innerHTML = '<div class="rx-ticket-head"><h2>' + h(S.pendingTable ? "طاولة جديدة" : "طلب جديد") + '</h2></div><p class="rx-empty">اختر الأطباق لبدء الطلب.</p>';
			return;
		}
		const rounds = {};
		o.lines.forEach(function (l) { (rounds[l.round_no || 0] = rounds[l.round_no || 0] || []).push(l); });
		const head = '<div class="rx-ticket-head"><h2>' + h(CHANNEL_AR[o.channel] || o.channel) + (o.table ? " · " + h(tableName(o.table)) : "") + "</h2><small>" + h(o.name) + "</small></div>";
		const body = Object.keys(rounds).sort(function (a, b) { return a - b; }).map(function (r) {
			return (Number(r) ? '<h3 class="rx-sec">دفعة ' + h(r) + "</h3>" : '<h3 class="rx-sec">لم تُرسل بعد</h3>') + '<ul class="rx-lines">' + rounds[r].map(function (l) {
				const voided = l.kitchen_status === "Void";
				return '<li class="rx-line st-' + h(l.kitchen_status) + '"><div><b>' + h(l.qty) + " × " + h(l.menu_item) + "</b>" +
					(l.modifiers_text ? "<small>" + h(l.modifiers_text) + "</small>" : "") + (l.note ? "<small>" + h(l.note) + "</small>" : "") +
					'<span class="rx-state">' + h(STATUS_AR[l.kitchen_status] || l.kitchen_status) + (voided && l.void_reason ? " — " + h(l.void_reason) : "") + "</span></div>" +
					"<div class=\"rx-amt\">" + (voided ? "" : money(l.amount)) + "</div>" + lineActions(o, l) + "</li>";
			}).join("") + "</ul>";
		}).join("") || '<p class="rx-empty">لا توجد أطباق بعد.</p>';
		el.innerHTML = head + '<div class="rx-ticket-body">' + body + "</div>" + totals(o) + ticketButtons(o);
	}

	function tableName(id) { const t = S.tables.filter(function (x) { return x.name === id; })[0]; return t ? t.table_name : id; }

	function lineActions(o, l) {
		if (o.status !== "Open" || l.kitchen_status === "Void") return "";
		const btns = [];
		if (l.kitchen_status === "Draft") {
			btns.push('<button type="button" class="rx-icon" data-act="remove" data-line="' + h(l.name) + '" aria-label="حذف">✕</button>');
		} else {
			if (l.kitchen_status === "Ready") btns.push('<button type="button" class="rx-mini" data-act="serve" data-line="' + h(l.name) + '">تم التقديم</button>');
			btns.push('<button type="button" class="rx-mini rx-mini-quiet" data-act="void" data-line="' + h(l.name) + '">إلغاء</button>');
		}
		return '<div class="rx-line-acts">' + btns.join("") + "</div>";
	}

	function totals(o) {
		const rows = [["المجموع", o.subtotal]];
		if (RX.num(o.discount)) rows.push(["الخصم", -o.discount]);
		if (RX.num(o.delivery_fee)) rows.push(["رسوم التوصيل", o.delivery_fee]);
		return '<div class="rx-totals">' + rows.map(function (r) { return "<div><span>" + h(r[0]) + "</span><span>" + money(r[1]) + "</span></div>"; }).join("") +
			'<div class="rx-total"><span>الإجمالي</span><span>' + money(o.total) + " " + h(S.profile.currency || "") + "</span></div></div>";
	}

	function ticketButtons(o) {
		if (o.status !== "Open") {
			const road = o.status === "Paid" && o.channel === "Delivery" && ["Pending", "On The Way"].indexOf(o.delivery_status || "Pending") >= 0;
			return '<div class="rx-done">' + (o.status === "Paid" ? "تم الدفع · فاتورة " + h(o.sales_invoice || "") : "ملغي") +
				(o.status === "Paid" && !o.stock_issued && o.stock_note ? '<small class="rx-warn">لم تُصرف المكونات من المخزن: ' + h(o.stock_note) + "</small>" : "") + "</div>" +
				(o.status === "Paid" && isCashier() ? '<div class="rx-buttons"><button type="button" class="rx-btn rx-btn-ghost" data-act="receipt">طباعة الإيصال</button></div>' : "") +
				(road ? '<div class="rx-buttons">' + deliveryBlock(o) + "</div>" : "");
		}
		const drafts = o.lines.some(function (l) { return l.kitchen_status === "Draft"; });
		const sent = o.lines.some(function (l) { return l.kitchen_status !== "Draft" && l.kitchen_status !== "Void"; });
		let b = '<div class="rx-buttons">';
		b += '<button type="button" class="rx-btn rx-btn-primary" data-act="send"' + (drafts ? "" : " disabled") + ">إرسال للمطبخ</button>";
		if (o.channel === "Dine-in") b += '<button type="button" class="rx-btn rx-btn-ghost" data-act="split"' + (o.lines.length > 1 || o.lines.some(function (l) { return l.qty > 1; }) ? "" : " disabled") + ">تقسيم</button>";
		if (isCashier()) {
			b += '<button type="button" class="rx-btn rx-btn-ghost" data-act="discount">خصم</button>';
			b += '<button type="button" class="rx-btn rx-btn-gold" data-act="pay"' + (sent && !drafts ? "" : " disabled") + ">دفع</button>";
			b += '<button type="button" class="rx-btn rx-btn-quiet" data-act="cancel">إلغاء الطلب</button>';
		}
		if (o.channel === "Delivery") b += deliveryBlock(o);
		return b + "</div>";
	}

	function deliveryBlock(o) {
		const next = { Pending: ["On The Way"], "On The Way": ["Delivered", "Failed"] }[o.delivery_status || "Pending"] || [];
		return '<div class="rx-delivery"><small>' + h(o.phone || "") + " · " + h(o.address || "") + "</small><small>السائق: " + h(o.driver || "—") + " · " + h(DELIVERY_AR[o.delivery_status] || "") + "</small>" +
			(isCashier() ? '<button type="button" class="rx-mini" data-act="driver">تعيين سائق</button>' : "") +
			next.map(function (n) { return '<button type="button" class="rx-mini" data-act="dstatus" data-to="' + n + '">' + h(DELIVERY_AR[n]) + "</button>"; }).join("") + "</div>";
	}

	// ---------------------------------------------------------------- actions
	async function reloadOrder(name) {
		const seq = ++S.seq;
		const order = await RX.call("pos_order", { order: name || S.order.name });
		const r = await Promise.all([RX.call("pos_tables", { branch: S.branch }), RX.call("pos_open_orders", { branch: S.branch })]);
		if (seq !== S.seq) return;
		S.order = order; S.pendingTable = null; S.pendingChannel = null;
		S.tables = r[0]; S.opens = r[1];
		render();
	}

	async function ensureOrder() {
		if (S.order && S.order.status === "Open") return S.order.name;
		if (S.pendingTable) return RX.call("open_order", { branch: S.branch, channel: "Dine-in", table: S.pendingTable }, true);
		if (S.pendingChannel) return RX.call("open_order", Object.assign({ branch: S.branch }, S.pendingChannel), true);
		throw new Error("اختر طاولة أو افتح طلباً جديداً أولاً");
	}

	async function addDish(name, mods, note) {
		const dish = S.menu.dishes.filter(function (d) { return d.name === name; })[0];
		const orderName = await ensureOrder();
		await RX.call("add_line", { order: orderName, menu_item: dish.name, qty: 1, modifiers: JSON.stringify(mods || []), note: note || null }, true);
		await reloadOrder(orderName);
	}

	async function chooseModifiers(dish) {
		const picks = dish.modifiers || [];
		if (!picks.length) return { mods: [], note: null };
		const root = $("dialog");
		return new Promise(function (resolve) {
			root.innerHTML = '<div class="rx-modal-back"><form class="rx-modal" role="dialog" aria-modal="true"><h2>' + h(dish.item_name) + "</h2>" +
				picks.map(function (m, i) {
					return '<label class="rx-check"><input type="checkbox" name="m" value="' + i + '"><span>' + (m.kind === "Add" ? "+ " : m.kind === "Remove" ? "بدون " : "") + h(m.label) +
						(m.kind === "Add" && m.price ? " (" + money(m.price) + ")" : "") + "</span></label>";
				}).join("") + '<label class="rx-field"><span>ملاحظة</span><input name="note" type="text"></label>' +
				'<div class="rx-actions"><button type="button" class="rx-btn rx-btn-quiet" data-cancel>إلغاء</button><button type="submit" class="rx-btn rx-btn-primary">إضافة</button></div></form></div>';
			const form = root.querySelector("form");
			form.addEventListener("submit", function (ev) {
				ev.preventDefault();
				const chosen = Array.prototype.slice.call(form.querySelectorAll('input[name="m"]:checked')).map(function (c) { return picks[Number(c.value)].label; });
				const note = form.querySelector('input[name="note"]').value.trim();
				RX.closeDialog(); resolve({ mods: chosen, note: note || null });
			});
			form.querySelector("[data-cancel]").addEventListener("click", function () { RX.closeDialog(); resolve(null); });
		});
	}

	async function pay() {
		const o = S.order;
		const quote = await RX.call("pay_quote", { order: o.name }, true);     // the real total: taxes and rounding included
		const due = quote.total;
		const modes = S.profile.modes;
		const fields = modes.map(function (m) { return { name: "m_" + m.name, label: m.name + (m.type === "Cash" ? " (نقدي)" : ""), type: "number", value: "", placeholder: "0" }; });
		const cash = modes.filter(function (m) { return m.type === "Cash"; })[0];
		if (cash) { const f = fields.filter(function (x) { return x.name === "m_" + cash.name; })[0]; f.value = due; }
		const r = await RX.ask("الدفع — الإجمالي " + money(due) + (RX.num(quote.taxes) ? " (شامل الضريبة " + money(quote.taxes) + ")" : ""), fields, "تأكيد الدفع");
		if (!r) return;
		const payments = modes.map(function (m) { return { mode_of_payment: m.name, amount: RX.num(r["m_" + m.name]) }; }).filter(function (p) { return p.amount > 0; });
		const res = await RX.call("close_order", { order: o.name, payments: JSON.stringify(payments) }, true);
		RX.flash("تم الدفع" + (res.change ? " · الباقي " + money(res.change) : "") + (res.stock_problem ? " · لم تُصرف المكونات" : ""), res.stock_problem ? "warn" : "ok");
		await reloadOrder(o.name);
		await printReceipt(o.name);
	}

	/* The receipt is a convenience: if it cannot be fetched or printed, the payment stays done and the cashier is told. */
	async function printReceipt(name) {
		try { RX.printReceipt(await RX.call("receipt", { order: name })); }
		catch (e) { RX.flash("تعذّرت طباعة الإيصال — جرّب «طباعة الإيصال» من الطلب", "warn"); }
	}

	async function split() {
		const o = S.order;
		const live = o.lines.filter(function (l) { return l.kitchen_status !== "Void"; });
		const r = await RX.ask("تقسيم الفاتورة — اكتب عدد القطع المنقولة لكل طبق", live.map(function (l) {
			return { name: "q_" + l.name, label: l.menu_item + " (" + l.qty + ")", type: "number", value: "" };
		}), "نقل إلى فاتورة جديدة");
		if (!r) return;
		const picks = live.map(function (l) { return [l.name, RX.num(r["q_" + l.name])]; }).filter(function (p) { return p[1] > 0; });
		const res = await RX.call("split_order", { order: o.name, picks: JSON.stringify(picks) }, true);
		RX.flash("تم التقسيم: الطلب الجديد " + res.new_order);
		await reloadOrder(o.name);
	}

	async function newOrder(channel) {
		let fields = [];
		if (channel === "Delivery") {
			fields = [{ name: "phone", label: "الهاتف", type: "tel" }, { name: "address", label: "العنوان", type: "textarea" }];
			if (isCashier()) fields.push({ name: "delivery_fee", label: "رسوم التوصيل", type: "number", value: "" });
		}
		if (channel === "Aggregator") fields = [
			{ name: "partner", label: "التطبيق", type: "select", options: S.profile.partners.map(function (p) { return { value: p.name, label: p.name }; }) },
			{ name: "external_ref", label: "رقم الطلب في التطبيق", type: "text" }];
		if (channel === "Aggregator" && !S.profile.partners.length) { RX.flash("أضف تطبيق توصيل من إعداد المطعم أولاً", "err"); return; }
		let args = { channel: channel };
		if (fields.length) {
			const r = await RX.ask(CHANNEL_AR[channel], fields, "فتح الطلب");
			if (!r) return;
			if (channel === "Delivery" && (!r.phone || !r.address)) { RX.flash("الهاتف والعنوان مطلوبان للتوصيل", "err"); return; }
			args = Object.assign(args, { phone: r.phone || null, address: r.address || null, partner: r.partner || null, external_ref: r.external_ref || null });
			if (channel === "Delivery" && RX.num(r.delivery_fee) > 0) args.delivery_fee = RX.num(r.delivery_fee);
		}
		S.order = null; S.pendingTable = null; S.pendingChannel = args;
		render();
	}

	const ACTIONS = {
		cat: function (d) { S.cat = d.cat; renderMenu(); },
		table: async function (d) {
			const t = S.tables.filter(function (x) { return x.name === d.table; })[0];
			const orders = (t && t.orders) || [];
			if (orders.length > 1) {                 // a split bill: the cashier picks which one
				const r = await RX.ask("اختر فاتورة الطاولة", [{ name: "o", label: "الفاتورة", type: "select",
					options: orders.map(function (o, i) { return { value: o.name, label: (o.split_from ? "فاتورة مقسّمة " : "فاتورة ") + (i + 1) + " — " + money(o.total) }; }) }], "فتح");
				if (r && r.o) await reloadOrder(r.o);
				return;
			}
			if (orders.length === 1) return reloadOrder(orders[0].name);
			S.order = null; S.pendingChannel = null; S.pendingTable = d.table; render();
		},
		"open-order": function (d) { return reloadOrder(d.order); },
		"new-order": function (d) { return newOrder(d.channel); },
		dish: async function (d) {
			const dish = S.menu.dishes.filter(function (x) { return x.name === d.dish; })[0];
			const pick = await chooseModifiers(dish);
			if (pick) await addDish(d.dish, pick.mods, pick.note);
		},
		remove: async function (d) { await RX.call("remove_line", { order: S.order.name, line: d.line }, true); await reloadOrder(); },
		send: async function () { const r = await RX.call("send_to_kitchen", { order: S.order.name }, true); RX.flash("أُرسل " + r.sent + " إلى المطبخ"); await reloadOrder(); },
		serve: async function (d) { await RX.call("kitchen_move", { order: S.order.name, line: d.line, to_status: "Served" }, true); await reloadOrder(); },
		"void": async function (d) {
			const l = S.order.lines.filter(function (x) { return x.name === d.line; })[0];
			const r = await RX.ask("إلغاء " + l.menu_item, [{ name: "reason", label: "السبب", type: "text" }], "إلغاء الطبق");
			if (!r) return;
			await RX.call("void_line", { order: S.order.name, line: d.line, reason: r.reason }, true); await reloadOrder();
		},
		split: split, pay: pay,
		discount: async function () {
			const r = await RX.ask("خصم على الطلب", [{ name: "discount", label: "قيمة الخصم", type: "number", value: S.order.discount || "" }], "تطبيق");
			if (!r) return;
			await RX.call("set_discount", { order: S.order.name, discount: RX.num(r.discount) }, true); await reloadOrder();
		},
		cancel: async function () {
			const r = await RX.ask("إلغاء الطلب", [{ name: "reason", label: "السبب", type: "text" }], "إلغاء الطلب");
			if (!r) return;
			await RX.call("cancel_order", { order: S.order.name, reason: r.reason }, true);
			S.order = null; await loadBranch();
		},
		driver: async function () {
			const r = await RX.ask("تعيين سائق", [{ name: "driver", label: "البريد الإلكتروني للسائق", type: "email", value: S.order.driver || "" }], "تعيين");
			if (!r) return;
			await RX.call("assign_driver", { order: S.order.name, driver: r.driver }, true); await reloadOrder();
		},
		receipt: async function () { await printReceipt(S.order.name); },
		dstatus: async function (d) { await RX.call("set_delivery_status", { order: S.order.name, to_status: d.to }, true); await reloadOrder(); },
	};

	document.addEventListener("click", function (ev) {
		const left = ev.target.closest("[data-left]");
		if (left) { S.left = left.dataset.left; renderLeft(); return; }
		const el = ev.target.closest("[data-act]");
		if (!el || el.disabled) return;
		const fn = ACTIONS[el.dataset.act];
		if (fn) guard(function () { return fn(el.dataset); });
	});
	$("branch").addEventListener("change", function (ev) {
		S.branch = ev.target.value; RX.store.set("rx_branch", S.branch);
		S.order = null; S.pendingTable = null; S.pendingChannel = null; refresh();
	});
	$("refresh").addEventListener("click", refresh);
	$("logout").addEventListener("click", RX.logout);
	setInterval(function () { if (!S.busy && !document.hidden && S.profile && !document.querySelector("#dialog .rx-modal")) { loadBranch().catch(function () { /* next tick */ }); } }, 20000);
	boot();
})();
