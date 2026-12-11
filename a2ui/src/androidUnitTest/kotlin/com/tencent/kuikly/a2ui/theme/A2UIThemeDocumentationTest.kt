package com.tencent.kuikly.a2ui.theme

import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class A2UIThemeDocumentationTest {
    @Test
    fun exampleIsTheCompleteSdkDefault() {
        val example = File("../theme/tokens.json")
        assertTrue(example.isFile, "The complete client configuration must be checked in")
        assertEquals(A2UIThemeJson.parse(A2UIThemeDefaults.JSON), A2UIThemeJson.parse(example.readText()))
    }

    @Test
    fun everyBuiltInTokenHasAChineseDocumentationRow() {
        val document = File("../docs/a2ui-theme.md").readText()
        val defaults = A2UIThemeJson.parse(A2UIThemeDefaults.JSON)
        for (section in listOf("colors", "typography", "shape")) {
            val tokens = defaults[section] as Map<*, *>
            for (token in tokens.keys) {
                assertTrue(document.contains("| `$token` |"), "Missing $section.$token documentation row")
            }
        }
        for (field in listOf("size", "lineHeight", "weight", "color", "fontFamily", "letterSpacing")) {
            assertTrue(document.contains("| `$field` |"), "Missing typography field documentation: $field")
        }
    }
}
