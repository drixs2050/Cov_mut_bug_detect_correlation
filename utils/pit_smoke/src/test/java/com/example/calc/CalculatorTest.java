package com.example.calc;

import org.junit.Test;
import static org.junit.Assert.*;

public class CalculatorTest {
    @Test
    public void adds() {
        assertEquals(5, new Calculator().add(2, 3));
    }
    @Test
    public void divides() {
        assertEquals(2, new Calculator().div(6, 3));
    }
}
