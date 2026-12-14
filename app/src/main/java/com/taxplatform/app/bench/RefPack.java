package com.taxplatform.app.bench;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.regex.Pattern;

/** BENCH_ONLY stand-in pack, Java port of ref_pack.py. Every parameter is INVENTED for benchmarking, NOT law. */
public final class RefPack {
    private RefPack() {}

    public static final class PackException extends RuntimeException {
        public final String code;
        PackException(String code) { super(code); this.code = code; }
    }

    public record Result(BigDecimal taxable, BigDecimal tax, BigDecimal cess, BigDecimal total) {}

    private record Regime(BigDecimal std, BigDecimal rebateUpto, BigDecimal[] uppers, BigDecimal[] rates) {}

    private static final Pattern MONEY = Pattern.compile("^(0|[1-9][0-9]{0,12})\\.[0-9]{2}$");
    private static final BigDecimal TEN = BigDecimal.TEN;
    private static final BigDecimal HUNDRED = BigDecimal.valueOf(100);
    private static final BigDecimal CESS_PERCENT = BigDecimal.valueOf(4);
    private static final BigDecimal ZERO = BigDecimal.ZERO;
    private static final Regime NEW = new Regime(bd("20000.00"), bd("150000.00"),
            new BigDecimal[] {bd("100000.00"), bd("400000.00"), bd("800000.00"), null},
            new BigDecimal[] {bd("0"), bd("10"), bd("20"), bd("30")});
    private static final Regime OLD = new Regime(bd("10000.00"), bd("100000.00"),
            new BigDecimal[] {bd("50000.00"), bd("300000.00"), bd("600000.00"), null},
            new BigDecimal[] {bd("0"), bd("10"), bd("25"), bd("40")});
    static volatile int sink;

    private static BigDecimal bd(String s) { return new BigDecimal(s); }

    private static BigDecimal money(String s) {
        if (s == null || !MONEY.matcher(s).matches()) throw new PackException("BAD_MONEY");
        return new BigDecimal(s);
    }

    private static BigDecimal roundTen(BigDecimal x) {
        return x.divide(TEN).setScale(0, RoundingMode.HALF_UP).multiply(TEN);
    }

    private static Result core(Regime p, BigDecimal gross) {
        BigDecimal taxable = roundTen(gross.subtract(p.std()).max(ZERO));
        BigDecimal tax = ZERO;
        if (taxable.compareTo(p.rebateUpto()) > 0) {
            BigDecimal lower = ZERO;
            for (int k = 0; k < p.uppers().length; k++) {
                BigDecimal upper = p.uppers()[k];
                BigDecimal top = upper == null ? taxable : taxable.min(upper);
                if (top.compareTo(lower) > 0) {
                    tax = tax.add(top.subtract(lower).multiply(p.rates()[k]).divide(HUNDRED));
                }
                if (upper == null || taxable.compareTo(upper) <= 0) break;
                lower = upper;
            }
        }
        tax = tax.setScale(2, RoundingMode.HALF_UP);
        BigDecimal cess = tax.multiply(CESS_PERCENT).divide(HUNDRED).setScale(2, RoundingMode.HALF_UP);
        BigDecimal total = roundTen(tax.add(cess));
        return new Result(taxable.setScale(2, RoundingMode.HALF_UP), tax, cess, total.setScale(2, RoundingMode.HALF_UP));
    }

    public static Result compute(String regime, String salary, String interest, int repeat) {
        Regime p = "NEW".equals(regime) ? NEW : "OLD".equals(regime) ? OLD : null;
        if (p == null) throw new PackException("BAD_REGIME");
        BigDecimal gross = money(salary).add(money(interest));
        if (repeat < 1 || repeat > 10000) throw new PackException("BAD_REPEAT");
        Result r = null;
        for (int n = 0; n < repeat; n++) {
            r = core(p, gross);
            sink ^= r.total().hashCode();   // keep the JIT honest: the loop body has an observable effect
        }
        return r;
    }
}
