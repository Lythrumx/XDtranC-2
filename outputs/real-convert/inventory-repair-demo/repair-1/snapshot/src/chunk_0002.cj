package migration

import std.console.Console

main(): Int64 {
    let tests: Array<Test> = [
        ("empty", { =>
            let s = Inventory()
            expect(s.size() == 0 && s.value() == 0, "empty")
        }),
        ("create", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 10)
            expect(s.available("a") == 10 && s.value() == 1250, "create")
        }),
        ("duplicate", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 10)
            invalid({ => s.create("a", "Other", 9, 2) })
            expect(s.get("a").name == "Apple" && s.value() == 1250, "unchanged")
        }),
        ("empty_id", { =>
            let s = Inventory()
            invalid({ => s.create("", "Apple", 1, 1) })
        }),
        ("empty_name", { =>
            let s = Inventory()
            invalid({ => s.create("a", "", 1, 1) })
        }),
        ("negative_price", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", -1, 1) })
        }),
        ("price_limit", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1000000001, 1) })
        }),
        ("negative_stock", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1, -1) })
        }),
        ("stock_limit", { =>
            let s = Inventory()
            invalid({ => s.create("a", "Apple", 1, 1000001) })
        }),
        ("unknown_get", { =>
            let s = Inventory()
            invalid({ =>
                let ignored = s.get("missing")
                ()
            })
        }),
        ("unknown_restock", { =>
            let s = Inventory()
            invalid({ => s.restock("missing", 1) })
        }),
        ("unknown_reserve", { =>
            let s = Inventory()
            invalid({ => s.reserve("missing", 1) })
        }),
        ("unknown_release", { =>
            let s = Inventory()
            invalid({ => s.release("missing", 1) })
        }),
        ("unknown_ship", { =>
            let s = Inventory()
            invalid({ =>
                let ignored = s.ship("missing", 1)
                ()
            })
        }),
        ("unknown_erase", { =>
            let s = Inventory()
            invalid({ => s.erase("missing") })
        }),
        ("restock", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.restock("a", 3)
            expect(s.available("a") == 8, "restock")
        }),
        ("restock_overflow", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 1000000)
            invalid({ => s.restock("a", 1) })
            expect(s.available("a") == 1000000, "unchanged")
        }),
        ("reserve", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 3)
            expect(s.available("a") == 2 && s.value() == 50, "reservation")
        }),
        ("reserve_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", 6) })
            expect(s.available("a") == 5, "unchanged")
        }),
        ("release", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 3)
            s.release("a", 2)
            expect(s.available("a") == 4, "release")
        }),
        ("release_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", 1) })
            expect(s.available("a") == 5, "unchanged")
        }),
        ("ship", { =>
            let s = Inventory()
            s.create("a", "Apple", 125, 5)
            s.reserve("a", 3)
            expect(s.ship("a", 2) == 250, "shipment value")
            expect(s.get("a").quantity == 3 && s.get("a").reserved == 1, "shipment stock")
        }),
        ("ship_excess", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let ignored = s.ship("a", 1)
                ()
            })
            expect(s.get("a").quantity == 5, "unchanged")
        }),
        ("erase", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.erase("a")
            expect(s.size() == 0 && s.value() == 0, "erase")
        }),
        ("erase_reserved", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 1)
            invalid({ => s.erase("a") })
            expect(s.size() == 1, "unchanged")
        }),
        ("low_stock_sorted", { =>
            let s = Inventory()
            s.create("z", "Zebra", 10, 2)
            s.create("a", "Apple", 10, 3)
            let ids = s.low_stock(3)
            expect(ids.size == 2 && ids[0] == "a" && ids[1] == "z", "sorted ids")
        }),
        ("low_stock_reserved", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            s.reserve("a", 4)
            let ids = s.low_stock(1)
            expect(ids.size == 1 && ids[0] == "a", "available stock")
        }),
        ("negative_threshold", { =>
            let s = Inventory()
            invalid({ =>
                let ignored = s.low_stock(-1)
                ()
            })
        }),
        ("large_value", { =>
            let s = Inventory()
            s.create("a", "Apple", 1000000000, 1000000)
            expect(s.value() == 1000000000000000, "64 bit value")
        }),
        ("free_product", { =>
            let s = Inventory()
            s.create("a", "Apple", 0, 10)
            s.reserve("a", 10)
            expect(s.ship("a", 10) == 0 && s.available("a") == 0, "free shipment")
        }),
        ("restock_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.restock("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("restock_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.restock("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("reserve_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("reserve_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.reserve("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("release_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", 0) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("release_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ => s.release("a", -1) })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("ship_zero", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let ignored = s.ship("a", 0)
                ()
            })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("ship_negative", { =>
            let s = Inventory()
            s.create("a", "Apple", 10, 5)
            invalid({ =>
                let ignored = s.ship("a", -1)
                ()
            })
            expect(s.available("a") == 5 && s.get("a").reserved == 0, "unchanged")
        }),
        ("lifecycle_1", { =>
            let s = Inventory()
            s.create("a", "Apple", 101, 7)
            s.reserve("a", 7)
            s.release("a", 1)
            expect(s.ship("a", 6) == 606, "shipment value")
            expect(s.available("a") == 1, "remaining available")
            expect(s.value() == 101, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_2", { =>
            let s = Inventory()
            s.create("a", "Apple", 202, 14)
            s.reserve("a", 14)
            s.release("a", 2)
            expect(s.ship("a", 12) == 2424, "shipment value")
            expect(s.available("a") == 2, "remaining available")
            expect(s.value() == 404, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_3", { =>
            let s = Inventory()
            s.create("a", "Apple", 303, 21)
            s.reserve("a", 21)
            s.release("a", 3)
            expect(s.ship("a", 18) == 5454, "shipment value")
            expect(s.available("a") == 3, "remaining available")
            expect(s.value() == 909, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_4", { =>
            let s = Inventory()
            s.create("a", "Apple", 404, 28)
            s.reserve("a", 28)
            s.release("a", 4)
            expect(s.ship("a", 24) == 9696, "shipment value")
            expect(s.available("a") == 4, "remaining available")
            expect(s.value() == 1616, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_5", { =>
            let s = Inventory()
            s.create("a", "Apple", 505, 35)
            s.reserve("a", 35)
            s.release("a", 5)
            expect(s.ship("a", 30) == 15150, "shipment value")
            expect(s.available("a") == 5, "remaining available")
            expect(s.value() == 2525, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_6", { =>
            let s = Inventory()
            s.create("a", "Apple", 606, 42)
            s.reserve("a", 42)
            s.release("a", 6)
            expect(s.ship("a", 36) == 21816, "shipment value")
            expect(s.available("a") == 6, "remaining available")
            expect(s.value() == 3636, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_7", { =>
            let s = Inventory()
            s.create("a", "Apple", 707, 49)
            s.reserve("a", 49)
            s.release("a", 7)
            expect(s.ship("a", 42) == 29694, "shipment value")
            expect(s.available("a") == 7, "remaining available")
            expect(s.value() == 4949, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_8", { =>
            let s = Inventory()
            s.create("a", "Apple", 808, 56)
            s.reserve("a", 56)
            s.release("a", 8)
            expect(s.ship("a", 48) == 38784, "shipment value")
            expect(s.available("a") == 8, "remaining available")
            expect(s.value() == 6464, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        }),
        ("lifecycle_9", { =>
            let s = Inventory()
            s.create("a", "Apple", 909, 63)
            s.reserve("a", 63)
            s.release("a", 9)
            expect(s.ship("a", 54) == 49086, "shipment value")
            expect(s.available("a") == 9, "remaining available")
            expect(s.value() == 8181, "remaining value")
            s.erase("a")
            expect(s.size() == 0, "lifecycle complete")
        })
    ]

    var failed: Int64 = 0
    for (test in tests) {
        let (name, operation) = test
        try {
            operation()
            println("PASS: ${name}")
        } catch (error: Exception) {
            failed += 1
            Console.stdErr.write("FAIL: ${name}: ${error.message}\n")
        }
    }
    println("TOTAL=${tests.size} FAILED=${failed}")
    if (failed == 0) {
        return 0
    }
    return 1
}
