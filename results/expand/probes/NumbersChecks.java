package org.apache.commons.numbers.arrays;

import java.math.BigInteger;
import java.util.Arrays;
import java.util.Objects;
import java.util.stream.IntStream;
import org.apache.commons.numbers.angle.CosAngle;
import org.apache.commons.numbers.angle.Reduce;
import org.apache.commons.numbers.combinatorics.Combinations;
import org.apache.commons.numbers.complex.Complex;
import org.apache.commons.numbers.core.DD;
import org.apache.commons.numbers.core.Norm;
import org.apache.commons.numbers.core.Precision;

// Pinned lab fixtures only. No input from the model is executed.
public final class NumbersChecks {
    private static void check(String test, Object expected, Object actual) {
        if (!Objects.equals(expected, actual)) {
            throw new AssertionError(test + " expected " + expected + " got " + actual);
        }
        System.out.println(test + " = " + actual);
    }

    private static int[] digits(int k, int largest) {
        int[] a = IntStream.range(0, k).toArray();
        a[k - 1] = largest;
        return a;
    }

    private static BigInteger value(int n, int[] a) {
        BigInteger v = BigInteger.ZERO;
        for (int i = a.length - 1; i >= 0; i--) {
            v = v.multiply(BigInteger.valueOf(n)).add(BigInteger.valueOf(a[i]));
        }
        return v;
    }

    private static void compare(int n, int k, int last, int next, String observed) {
        int[] a = digits(k, last);
        int[] b = digits(k, next);
        check("base " + n + " width " + k + " exact comparison", -1,
              value(n, a).compareTo(value(n, b)));
        String result;
        try {
            result = Integer.toString(Combinations.of(n, k).comparator().compare(a, b));
        } catch (ArithmeticException e) {
            result = e.getClass().getSimpleName();
        }
        check("base " + n + " width " + k + " library comparison", observed, result);
    }

    private static void median(int[] a) {
        int[] ordered = a.clone();
        Arrays.sort(ordered);
        Sorting.upperMedian4(a, 0, 1, 2, 3);
        if (a[2] != ordered[2] || a[3] != ordered[3]) throw new AssertionError("median");
        Arrays.sort(a);
        if (!Arrays.equals(a, ordered)) throw new AssertionError("permutation");
    }

    public static void main(String[] args) {
        double inf = Double.POSITIVE_INFINITY;
        double max = Double.MAX_VALUE;
        double min = Double.MIN_VALUE;
        double[] unit = {1};
        double[] big = {1e200};
        check("4 identical unit vectors", 1.0, CosAngle.value(unit, unit));
        check("4 identical large vectors", inf, CosAngle.value(big, big));

        check("5 ordinary remainder", 1.0, new Reduce(0, 2).applyAsDouble(5));
        check("5 extreme Java remainder", 0.0, max % min);
        check("5 extreme library remainder", -inf, new Reduce(0, min).applyAsDouble(max));

        double[] a = {3, 1, 2};
        double[] copy = a.clone();
        double[] alias = a.clone();
        SortInPlace.ASCENDING.apply(a, copy);
        SortInPlace.ASCENDING.apply(alias, alias);
        check("60 distinct arrays", "[1.0, 2.0, 3.0]", Arrays.toString(copy));
        check("60 aliased array", "[2.0, 3.0, 1.0]", Arrays.toString(alias));

        median(new int[]{100, 0, 101, 1});
        for (int i = 0; i < 256; i++) {
            median(new int[]{i & 3, i >> 2 & 3, i >> 4 & 3, i >> 6 & 3});
        }
        System.out.println("65 specified input and all 256 four-element arrays over [0,3] passed");

        compare(20, 3, 18, 19, "-1");
        compare(20, 19, 18, 19, "ArithmeticException");
        compare(30, 13, 16, 19, "1");

        check("120 real-only logarithm", Math.log(1e300),
              Complex.ofCartesian(1e300, 0).log().getReal());
        check("120 JDK log of magnitude", Math.log(1e300), Math.log(Math.hypot(1e300, min)));
        check("120 subnormal imaginary logarithm", inf,
              Complex.ofCartesian(1e300, min).log().getReal());

        check("166 ordinary reciprocal power", 0.125, DD.of(2).pow(-3).doubleValue());
        check("166 exact binary power", 0x1p-1024, Math.scalb(1.0, -1024));
        System.out.println("166 documented overflow case = " + DD.of(2).pow(-1024).doubleValue());

        check("184 finite norm", 5.0, Norm.L2.of(3, 4));
        check("184 infinity with nonzero", inf, Norm.L2.of(inf, 1));
        check("184 infinity with zero, array", inf, Norm.L2.of(new double[]{inf, 0}));
        check("184 infinity with zero, two arguments", Double.NaN, Norm.L2.of(inf, 0));
        check("184 infinity with zeros, array", inf, Norm.L2.of(new double[]{inf, 0, 0}));
        check("184 infinity with zeros, three arguments", Double.NaN, Norm.L2.of(inf, 0, 0));

        check("189 unit scale", true, Precision.equalsWithRelativeTolerance(1, -1, 2));
        check("189 maximum scale, normalized difference", 2.0, Math.abs(max/max - (-max)/max));
        check("189 maximum scale, relative tolerance 2", false, Precision.equalsWithRelativeTolerance(max, -max, 2));
    }
}
