/* Collects what the HMRC fraud prevention headers need from the browser, then posts the operation. */
(function () {
    "use strict";
    function deviceId() {
        var key = "om_l10n_uk_mtd_device_id";
        var value = window.localStorage.getItem(key);
        if (!value) {
            value = window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID()
                : "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
                    var r = Math.random() * 16 | 0;
                    return (c === "x" ? r : (r & 0x3 | 0x8)).toString(16);
                });
            window.localStorage.setItem(key, value);
        }
        return value;
    }
    function timezone() {
        var offset = -new Date().getTimezoneOffset();
        var sign = offset >= 0 ? "+" : "-";
        offset = Math.abs(offset);
        var pad = function (n) { return (n < 10 ? "0" : "") + n; };
        return "UTC" + sign + pad(Math.floor(offset / 60)) + ":" + pad(offset % 60);
    }
    document.addEventListener("DOMContentLoaded", function () {
        var form = document.getElementById("om_mtd_form");
        var info = {
            user_agent: navigator.userAgent,
            device_id: deviceId(),
            screens: [{
                width: window.screen.width,
                height: window.screen.height,
                scaling_factor: window.devicePixelRatio || 1,
                colour_depth: window.screen.colorDepth,
            }],
            window_width: window.innerWidth,
            window_height: window.innerHeight,
            timezone: timezone(),
        };
        form.elements.client_info.value = JSON.stringify(info);
        form.submit();
    });
})();
