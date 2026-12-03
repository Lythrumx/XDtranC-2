package migration

import std.collection.ArrayList

foreign func fopen(path: CString, mode: CString): CPointer<UInt8>
foreign func fputs(text: CString, stream: CPointer<UInt8>): Int32
foreign func fgetc(stream: CPointer<UInt8>): Int32
foreign func fclose(stream: CPointer<UInt8>): Int32
foreign func putchar(value: Int32): Int32
foreign func remove(path: CString): Int32

main(): Int64 {
    let line = ArrayList<Int32>()
    unsafe {
        let path = LibC.mallocCString("xdtranc_bench_io.tmp")
        let writeMode = LibC.mallocCString("w")
        let output = fopen(path, writeMode)
        LibC.free(writeMode)
        if (!output.isNull()) {
            let text = LibC.mallocCString("hello\n")
            fputs(text, output)
            LibC.free(text)
            fclose(output)
        }

        let readMode = LibC.mallocCString("r")
        let input = fopen(path, readMode)
        LibC.free(readMode)
        if (!input.isNull()) {
            while (true) {
                let value = fgetc(input)
                if (value < 0 || value == 10) {
                    break
                }
                line.add(value)
            }
        }

        for (value in line) {
            putchar(value)
        }
        putchar(10)
        remove(path)
        if (!input.isNull()) {
            fclose(input)
        }
        LibC.free(path)
    }
    return 0
}
