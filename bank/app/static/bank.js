/* Plain JavaScript helpers for the mock bank UI (no event logging yet). */
(function () {
  function syncRailFields(railSelectId, ifscWrapId, hintId) {
    const sel = document.getElementById(railSelectId);
    const wrap = document.getElementById(ifscWrapId);
    const hint = document.getElementById(hintId);
    if (!sel || !wrap) return;

    function update() {
      const isGeneric = sel.value === "generic";
      wrap.style.display = isGeneric ? "block" : "none";
      if (hint) {
        hint.textContent = isGeneric
          ? "Generic rail: account + IFSC transfer with no name lookup."
          : "UPI-style rail: instant VPA transfer with verified name lookup.";
      }
    }
    sel.addEventListener("change", update);
    update();
  }

  document.addEventListener("DOMContentLoaded", function () {
    syncRailFields("payee-rail", "payee-ifsc-wrap", "payee-rail-hint");
    syncRailFields("transfer-rail", "transfer-ifsc-wrap", "transfer-rail-hint");
  });
})();
