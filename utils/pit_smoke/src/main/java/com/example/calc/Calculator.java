package com.example.calc;

public class Calculator {
    public int add(int a, int b) {
        return a + b;
    }
    public int div(int a, int b) {
        return a / b; // simple (and intentionally fragile if b==0)
    }
}
