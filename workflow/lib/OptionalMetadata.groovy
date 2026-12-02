/** Eager JSON metadata with independent nested objects at every task boundary. */
class OptionalMetadata {
    static Object copyValue(Object value) {
        if (value instanceof Map) {
            Map result = new LinkedHashMap()
            value.each { key, child -> result[key] = copyValue(child) }
            return result
        }
        if (value instanceof List) return value.collect { copyValue(it) }
        return value
    }

    static Map readJson(Object path) {
        def value = new groovy.json.JsonSlurperClassic().parseText(path.text)
        if (!(value instanceof Map)) throw new IllegalArgumentException('Expected a JSON object')
        return copyCase(value)
    }

    static Map copyCase(Map value) { (Map) copyValue(value) }
}
