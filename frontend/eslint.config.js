import tseslint from 'typescript-eslint'

export default tseslint.config(
  { ignores: ['convex/_generated/**', 'dist/**'] },
  ...tseslint.configs.recommended,
)
