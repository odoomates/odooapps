import { formatFloat } from "@web/core/utils/numbers";

export function formatQuantity(value) {
    return formatFloat(value, { digits: [false, 6], trailingZeros: false });
}
