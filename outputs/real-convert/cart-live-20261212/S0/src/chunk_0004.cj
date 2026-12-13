package migration

func expect(condition: Bool, message: String): Unit {
    if (!condition) {
        throw Exception(message)
    }
}

func expect_invalid(operation: () -> Unit): Unit {
    try {
        operation()
    } catch (error: IllegalArgumentException) {
        return ()
    }
    throw Exception("expected invalid_argument")
}

main(): Int64 {
    let tests: Array<(String, () -> Unit)> = [
        ("empty_cart", { =>
            let c = Cart()
            expect(c.size() == 0 && c.subtotal() == 0, "empty state")
        }),
        ("add_product", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect(c.size() == 1 && c.subtotal() == 250, "add")
        }),
        ("merge_quantity", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            c.add("a", "Apple", 125, 3)
            expect(c.quantity("a") == 5 && c.size() == 1, "merge")
        }),
        ("multiple_products", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            c.add("b", "Bread", 300, 1)
            expect(c.subtotal() == 550, "subtotal")
        }),
        ("discount", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect(c.total(20) == 200, "discount")
        }),
        ("rounding", { =>
            let c = Cart()
            c.add("a", "Apple", 101, 1)
            expect(c.total(50) == 50, "round down")
        }),
        ("full_discount", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            expect(c.total(100) == 0 && c.total(0) == 125, "endpoints")
        }),
        ("sorted_names", { =>
            let c = Cart()
            c.add("a", "Zebra", 10, 1)
            c.add("z", "Apple", 10, 1)
            let names = c.names()
            expect(names.size == 2 && names[0] == "Apple" && names[1] == "Zebra", "sort")
        }),
        ("remove", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            expect(c.remove("a") && !c.remove("a"), "remove")
            expect(c.subtotal() == 0 && c.quantity("a") == 0, "removed state")
        }),
        ("clear", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 1)
            c.clear()
            expect(c.size() == 0 && c.names().size == 0, "clear")
        }),
        ("invalid_input", { =>
            let c = Cart()
            expect_invalid({ => c.add("", "Apple", 10, 1) })
            expect_invalid({ => c.add("a", "", 10, 1) })
            expect_invalid({ => c.add("a", "Apple", -1, 1) })
            expect_invalid({ => c.add("a", "Apple", 10, 0) })
            expect_invalid({ => c.add("a", "Apple", 10, 1001) })
            expect_invalid({ => c.add("a", "Apple", 1000001, 1) })
            expect(c.size() == 0, "invalid input changed state")
        }),
        ("conflict_preserves_state", { =>
            let c = Cart()
            c.add("a", "Apple", 125, 2)
            expect_invalid({ => c.add("a", "Apple", 126, 1) })
            expect_invalid({ => c.add("a", "Pear", 125, 1) })
            expect(c.quantity("a") == 2 && c.subtotal() == 250, "mutation")
        }),
        ("quantity_limit", { =>
            let c = Cart()
            c.add("a", "Apple", 1, 1000)
            expect_invalid({ => c.add("a", "Apple", 1, 1) })
            expect(c.quantity("a") == 1000, "limit mutation")
        }),
        ("invalid_discount", { =>
            let c = Cart()
            expect_invalid({ =>
                let _ = c.total(-1)
                ()
            })
            expect_invalid({ =>
                let _ = c.total(101)
                ()
            })
        }),
        ("large_total", { =>
            let c = Cart()
            c.add("a", "A", 1000000, 1000)
            c.add("b", "B", 1000000, 1000)
            c.add("c", "C", 1000000, 1000)
            expect(c.subtotal() == 3000000000, "64-bit total")
        })
    ]
    var failed: Int64 = 0
    for (test in tests) {
        let (testName, operation) = test
        try {
            operation()
            println("PASS: ${testName}")
        } catch (error: Exception) {
            failed += 1
            eprintln("FAIL: ${testName}: ${error.message}")
        }
    }
    println("TOTAL=${tests.size} FAILED=${failed}")
    if (failed == 0) {
        return 0
    }
    return 1
}
