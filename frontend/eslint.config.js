import ts from "typescript-eslint";
export default [
  ...ts.configs.recommended,
  { ignores: ["dist/**", "coverage/**", "node_modules/**"] },
];
