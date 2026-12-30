/* 小工具脚本：轮播、规格选择、购物车交互、地址联动（原生 JS，无依赖） */
(function () {
  "use strict";

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  const CSRF = getCookie("shopxo_csrftoken") || (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value || "";

  window.shopxoRequest = function (url, data) {
    const body = new URLSearchParams(data || {});
    return fetch(url, {
      method: "POST",
      headers: {
        "X-Requested-With": "XMLHttpRequest",
        "X-CSRFToken": CSRF,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
      },
      credentials: "same-origin",
      body: body.toString(),
    }).then((res) => res.json());
  };

  function toast(message) {
    let box = document.querySelector(".shop-toast");
    if (!box) {
      box = document.createElement("div");
      box.className = "shop-toast";
      box.style.cssText =
        "position:fixed;left:50%;top:24px;transform:translateX(-50%);background:rgba(0,0,0,.8);color:#fff;" +
        "padding:10px 20px;border-radius:20px;font-size:13px;z-index:9999;transition:opacity .3s";
      document.body.appendChild(box);
    }
    box.textContent = message;
    box.style.opacity = "1";
    clearTimeout(box._timer);
    box._timer = setTimeout(function () {
      box.style.opacity = "0";
    }, 2000);
  }
  window.shopToast = toast;

  /* ---------------- 轮播 ---------------- */
  function initSlider() {
    const slider = document.querySelector(".slider");
    if (!slider) return;
    const slides = slider.querySelectorAll(".slide");
    const dots = slider.querySelectorAll(".dots span");
    if (slides.length < 2) return;
    let index = 0;
    function show(i) {
      slides.forEach((s, k) => s.classList.toggle("active", k === i));
      dots.forEach((d, k) => d.classList.toggle("active", k === i));
      index = i;
    }
    dots.forEach((dot, i) => dot.addEventListener("click", () => show(i)));
    setInterval(() => show((index + 1) % slides.length), 5000);
  }

  /* ---------------- 商品详情：规格 / 数量 / 购买 ---------------- */
  function initGoodsDetail() {
    const root = document.querySelector("[data-goods-detail]");
    if (!root) return;

    const goodsId = root.dataset.goodsId;
    const priceEl = root.querySelector("[data-price]");
    const oldPriceEl = root.querySelector("[data-old-price]");
    const stockEl = root.querySelector("[data-stock]");
    const qtyInput = root.querySelector("[data-qty]");
    const specGroups = root.querySelectorAll("[data-spec-group]");
    const buyBtn = root.querySelector("[data-buy]");
    const cartBtn = root.querySelector("[data-cart]");
    // 规格数据来自 json_script（页面内 #goods-spec-bases / #goods-spec-values），避免 HTML 属性注入
    const basesEl = document.getElementById("goods-spec-bases");
    const specValuesEl = document.getElementById("goods-spec-values");
    const bases = JSON.parse((basesEl && basesEl.textContent) || root.dataset.specBases || "[]");
    const specValues = JSON.parse((specValuesEl && specValuesEl.textContent) || root.dataset.specValues || "{}");

    const selected = {};

    function currentSpec() {
      return Object.keys(selected).map((type) => ({ type: type, value: selected[type] }));
    }

    function updatePrice() {
      const spec = currentSpec();
      let base = null;
      if (spec.length) {
        const values = spec.map((s) => s.value).sort();
        for (const id in specValues) {
          const vals = (specValues[id] || []).slice().sort();
          if (vals.length === values.length && vals.every((v, i) => v === values[i])) {
            base = bases.find((b) => String(b.id) === String(id));
            break;
          }
        }
        if (!base) {
          priceEl && (priceEl.textContent = "请选择完整规格");
          return null;
        }
      } else {
        base = bases[0];
      }
      if (!base) return null;
      if (priceEl) priceEl.textContent = "¥ " + Number(base.price).toFixed(2);
      if (oldPriceEl) {
        oldPriceEl.textContent = base.original_price > 0 ? "¥ " + Number(base.original_price).toFixed(2) : "";
      }
      if (stockEl) stockEl.textContent = base.inventory;
      return base;
    }

    specGroups.forEach((group) => {
      const type = group.dataset.specGroup;
      group.querySelectorAll("button").forEach((btn) => {
        btn.addEventListener("click", () => {
          group.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          selected[type] = btn.dataset.value;
          updatePrice();
        });
      });
    });

    root.querySelectorAll("[data-qty-btn]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const step = Number(btn.dataset.qtyBtn);
        const next = Math.max(1, (parseInt(qtyInput.value, 10) || 1) + step);
        qtyInput.value = next;
      });
    });

    function addToCart(after) {
      const base = updatePrice();
      const needSpec = specGroups.length > 0;
      if (needSpec && Object.keys(selected).length !== specGroups.length) {
        toast("请选择完整商品规格");
        return;
      }
      if (!base) return;
      window.shopxoRequest("/cart/add/", {
        goods_id: goodsId,
        stock: qtyInput.value,
        spec: JSON.stringify(currentSpec()),
      }).then((ret) => {
        if (ret.code === 0) {
          toast("已加入购物车");
          const badge = document.querySelector("[data-cart-total]");
          if (badge && ret.data && ret.data.cart_total !== undefined) badge.textContent = ret.data.cart_total;
          after && after();
        } else if (ret.code === -100) {
          location.href = "/user/login/?referer=" + encodeURIComponent(location.pathname);
        } else {
          toast(ret.msg || "操作失败");
        }
      });
    }

    cartBtn && cartBtn.addEventListener("click", () => addToCart());
    buyBtn &&
      buyBtn.addEventListener("click", () => {
        const base = updatePrice();
        const needSpec = specGroups.length > 0;
        if (needSpec && Object.keys(selected).length !== specGroups.length) {
          toast("请选择完整商品规格");
          return;
        }
        if (!base) return;
        const params = new URLSearchParams({
          buy_type: "goods",
          goods_id: goodsId,
          stock: qtyInput.value,
          spec: JSON.stringify(currentSpec()),
        });
        location.href = "/buy/confirm/?" + params.toString();
      });

    updatePrice();
  }

  /* ---------------- 购物车 ---------------- */
  function initCart() {
    const root = document.querySelector("[data-cart]");
    if (!root) return;

    root.querySelectorAll("[data-cart-delete]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.cartDelete;
        window.shopxoRequest("/cart/delete/", { ids: id }).then((ret) => {
          if (ret.code === 0) location.reload();
          else toast(ret.msg);
        });
      });
    });

    root.querySelectorAll("[data-cart-qty]").forEach((input) => {
      input.addEventListener("change", () => {
        const id = input.dataset.cartQty;
        window.shopxoRequest("/cart/stock/", { id: id, stock: input.value }).then((ret) => {
          if (ret.code === 0) location.reload();
          else {
            toast(ret.msg);
            input.value = input.dataset.origin;
          }
        });
      });
    });

    const checkAll = root.querySelector("[data-check-all]");
    const checks = root.querySelectorAll("[data-cart-check]");
    function updateSummary() {
      let total = 0;
      let count = 0;
      checks.forEach((c) => {
        if (c.checked) {
          const row = c.closest("tr");
          total += Number(row.dataset.total || 0);
          count += Number(row.dataset.stock || 0);
        }
      });
      const totalEl = root.querySelector("[data-cart-total-price]");
      const countEl = root.querySelector("[data-cart-total-count]");
      if (totalEl) totalEl.textContent = "¥ " + total.toFixed(2);
      if (countEl) countEl.textContent = count;
      return { total: total, ids: [...checks].filter((c) => c.checked).map((c) => c.value) };
    }
    checkAll &&
      checkAll.addEventListener("change", () => {
        checks.forEach((c) => {
          if (!c.disabled) c.checked = checkAll.checked;
        });
        updateSummary();
      });
    checks.forEach((c) => c.addEventListener("change", updateSummary));

    const checkoutBtn = root.querySelector("[data-checkout]");
    checkoutBtn &&
      checkoutBtn.addEventListener("click", () => {
        const { ids } = updateSummary();
        if (!ids.length) return toast("请选择要结算的商品");
        location.href = "/buy/confirm/?buy_type=cart&ids=" + ids.join(",");
      });
    updateSummary();
  }

  /* ---------------- 结算页：地址/支付方式选择 ---------------- */
  function initCheckout() {
    const form = document.querySelector("[data-checkout-form]");
    if (!form) return;
    const addressItems = form.querySelectorAll("[data-address]");
    addressItems.forEach((item) => {
      item.addEventListener("click", () => {
        addressItems.forEach((i) => i.classList.remove("active"));
        item.classList.add("active");
        form.querySelector("[name=address_id]").value = item.dataset.address;
      });
    });
    const payItems = form.querySelectorAll("[data-payment]");
    payItems.forEach((item) => {
      item.addEventListener("click", () => {
        payItems.forEach((i) => i.classList.remove("active"));
        item.classList.add("active");
        form.querySelector("[name=payment_id]").value = item.dataset.payment;
      });
    });
  }

  /* ---------------- 省市区联动 ---------------- */
  function initRegion() {
    const province = document.querySelector("[data-region=province]");
    const city = document.querySelector("[data-region=city]");
    const county = document.querySelector("[data-region=county]");
    if (!province || !city) return;

    function load(parent, target, selected) {
      if (!parent.value) return;
      fetch("/region/children/?pid=" + parent.value)
        .then((r) => r.json())
        .then((ret) => {
          target.innerHTML = '<option value="0">请选择</option>';
          (ret.data || []).forEach((item) => {
            const option = document.createElement("option");
            option.value = item.id;
            option.textContent = item.name;
            if (String(item.id) === String(selected || "")) option.selected = true;
            target.appendChild(option);
          });
        });
    }
    province.addEventListener("change", () => {
      load(province, city, "");
      if (county) county.innerHTML = '<option value="0">请选择</option>';
    });
    city.addEventListener("change", () => county && load(city, county, ""));
    if (county && province.dataset.selected) load(city, county, county.dataset.selected);
  }

  /* ---------------- 收藏 ---------------- */
  function initFavor() {
    const btn = document.querySelector("[data-favor]");
    if (!btn) return;
    btn.addEventListener("click", () => {
      window.shopxoRequest("/user/favor/toggle/", { goods_id: btn.dataset.favor }).then((ret) => {
        if (ret.code === 0) {
          btn.textContent = ret.data.is_favor ? "已收藏" : "收藏";
          btn.classList.toggle("btn-primary", !!ret.data.is_favor);
          toast(ret.msg);
        } else if (ret.code === -100) {
          location.href = "/user/login/?referer=" + encodeURIComponent(location.pathname);
        } else toast(ret.msg);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSlider();
    initGoodsDetail();
    initCart();
    initCheckout();
    initRegion();
    initFavor();
  });
})();
