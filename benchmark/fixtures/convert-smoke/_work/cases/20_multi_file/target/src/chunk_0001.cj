package migration

// Synthetic fixture used to exercise the validation pipeline end to end.
// See benchmark/fixtures/convert-smoke/README.md.
func square(x: Int64): Int64 {
    return x * x
}

func cube(x: Int64): Int64 {
    return x * x * x
}
