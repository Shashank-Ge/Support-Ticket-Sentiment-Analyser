import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Compass, Home } from 'lucide-react';
import { Card, EmptyState } from '../components/ui';

export default function NotFound() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="mx-auto max-w-lg py-12"
    >
      <Card>
        <EmptyState
          icon={Compass}
          title="Page not found"
          description="That route doesn't exist in this app. Try the analyzer instead."
          action={
            <Link to="/" className="btn-primary">
              <Home size={15} aria-hidden="true" />
              Back to Analyzer
            </Link>
          }
        />
      </Card>
    </motion.div>
  );
}
