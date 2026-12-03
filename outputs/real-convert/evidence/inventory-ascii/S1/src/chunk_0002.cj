package migration

import std.console.Console

func runInventoryTestsPart2(precedingTests: Array<(String, () -> Unit)>, expect: (Bool, String) -> Unit): Int64 {
    let tests: Array<(String, () -> Unit)> = [
        ("lifecycle_2", { =>
            var s = Inventory()
            s.create("a", "Apple", 202, 14)
            s.reserve("a", 14)
            s.release("a", 2)
            expect(s.ship("a", 12) == 2424i64, "shipment value")
            expect(s.available("a") == 2, "remaining available")
            expect(s.value() == 404i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_3", { =>
            var s = Inventory()
            s.create("a", "Apple", 303, 21)
            s.reserve("a", 21)
            s.release("a", 3)
            expect(s.ship("a", 18) == 5454i64, "shipment value")
            expect(s.available("a") == 3, "remaining available")
            expect(s.value() == 909i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_4", { =>
            var s = Inventory()
            s.create("a", "Apple", 404, 28)
            s.reserve("a", 28)
            s.release("a", 4)
            expect(s.ship("a", 24) == 9696i64, "shipment value")
            expect(s.available("a") == 4, "remaining available")
            expect(s.value() == 1616i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_5", { =>
            var s = Inventory()
            s.create("a", "Apple", 505, 35)
            s.reserve("a", 35)
            s.release("a", 5)
            expect(s.ship("a", 30) == 15150i64, "shipment value")
            expect(s.available("a") == 5, "remaining available")
            expect(s.value() == 2525i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_6", { =>
            var s = Inventory()
            s.create("a", "Apple", 606, 42)
            s.reserve("a", 42)
            s.release("a", 6)
            expect(s.ship("a", 36) == 21816i64, "shipment value")
            expect(s.available("a") == 6, "remaining available")
            expect(s.value() == 3636i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_7", { =>
            var s = Inventory()
            s.create("a", "Apple", 707, 49)
            s.reserve("a", 49)
            s.release("a", 7)
            expect(s.ship("a", 42) == 29694i64, "shipment value")
            expect(s.available("a") == 7, "remaining available")
            expect(s.value() == 4949i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_8", { =>
            var s = Inventory()
            s.create("a", "Apple", 808, 56)
            s.reserve("a", 56)
            s.release("a", 8)
            expect(s.ship("a", 48) == 38784i64, "shipment value")
            expect(s.available("a") == 8, "remaining available")
            expect(s.value() == 6464i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_9", { =>
            var s = Inventory()
            s.create("a", "Apple", 909, 63)
            s.reserve("a", 63)
            s.release("a", 9)
            expect(s.ship("a", 54) == 49086i64, "shipment value")
            expect(s.available("a") == 9, "remaining available")
            expect(s.value() == 8181i64, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        })
    ]

    func runOne(test: (String, () -> Unit)): Int64 {
        let (name, body) = test
        try {
            body()
            println("PASS: ${name}")
            return 0
        } catch (error: Exception) {
            Console.stdErr.write("FAIL: ${name}: ${error.getMessage()}\n")
            return 1
        }
    }

    var failed: Int64 = 0
    for (test in precedingTests) {
        failed += runOne(test)
    }
    for (test in tests) {
        failed += runOne(test)
    }
    println("TOTAL=${precedingTests.size + tests.size} FAILED=${failed}")
    return if (failed == 0) { 0 } else { 1 }
}
