// Loading state: forms marked data-loading disable their submit button and show a spinner.
document.querySelectorAll('form[data-loading]').forEach(function (f) {
  f.addEventListener('submit', function () {
    var b = f.querySelector('button[type=submit]');
    if (b) { b.disabled = true; b.innerHTML = '<span class="spinner-border spinner-border-sm"></span> ' + (b.dataset.loadingText || 'Working...'); }
  });
});
// Select-all checkbox for the admin feedback table.
var all = document.getElementById('select-all');
if (all) { all.addEventListener('change', function () { document.querySelectorAll('.row-check').forEach(function (c) { c.checked = all.checked; }); }); }
